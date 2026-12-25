from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import AuditLogs, UserManagementDelegations, UserRoles, Users
from app.services.account_management import grant_user_management_delegation
from tests.helpers import auth


def test_delegation_lifecycle_is_available_only_to_super_admin(
    client, make_user, world
):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    admin_headers = auth(client, admin_email)
    officer_headers = auth(client, officer_email)

    with SessionLocal() as db:
        officer = db.scalars(
            select(Users).where(Users.email == officer_email)
        ).one()
        assignment_id = db.scalar(
            select(UserRoles.id).where(UserRoles.user_id == officer.id)
        )

    denied_list = client.get(
        "/api/v1/user-management/delegations", headers=officer_headers
    )
    denied_grant = client.post(
        "/api/v1/user-management/delegations",
        headers=officer_headers,
        json={"user_role_id": assignment_id},
    )
    assert denied_list.status_code == 403
    assert denied_grant.status_code == 403

    granted = client.post(
        "/api/v1/user-management/delegations",
        headers=admin_headers,
        json={"user_role_id": assignment_id},
    )
    assert granted.status_code == 201
    delegation_id = granted.json()["id"]

    visible = client.get(
        "/api/v1/user-management/delegations", headers=admin_headers
    )
    assert visible.status_code == 200
    assert delegation_id in {row["id"] for row in visible.json()}

    denied_revoke = client.delete(
        f"/api/v1/user-management/delegations/{delegation_id}",
        headers=officer_headers,
    )
    assert denied_revoke.status_code == 403

    revoked = client.delete(
        f"/api/v1/user-management/delegations/{delegation_id}",
        headers=admin_headers,
    )
    assert revoked.status_code == 204

    with SessionLocal() as db:
        record = db.get(UserManagementDelegations, delegation_id)
        assert record is not None
        assert record.is_active is False
        assert record.revoked_at is not None
        audit_events = db.scalars(
            select(AuditLogs).where(
                AuditLogs.entity_type == "user_management_delegation",
                AuditLogs.entity_id == delegation_id,
                AuditLogs.action.in_([
                    "user_management.delegation.grant",
                    "user_management.delegation.revoke",
                ]),
            )
        ).all()
        assert {event.action for event in audit_events} == {
            "user_management.delegation.grant",
            "user_management.delegation.revoke",
        }
        db.delete(record)
        db.commit()


def test_delegated_officer_cannot_list_accounts_outside_faculty_scope(
    client, make_user, world, university_id
):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    admin_headers = auth(client, admin_email)

    other_faculty = client.post(
        "/api/v1/faculties",
        headers=admin_headers,
        json={
            "university_id": university_id,
            "name": "Out of Scope Faculty",
            "code": world["tag"] + "X",
        },
    )
    assert other_faculty.status_code == 201
    other_faculty_id = other_faculty.json()["id"]

    other_department = client.post(
        "/api/v1/departments",
        headers=admin_headers,
        json={
            "faculty_id": other_faculty_id,
            "name": "Out of Scope Department",
            "code": world["tag"] + "XD",
        },
    )
    assert other_department.status_code == 201
    other_department_id = other_department.json()["id"]

    outside_email = make_user(
        "dept_head",
        faculty_id=other_faculty_id,
        department_id=other_department_id,
    )

    with SessionLocal() as db:
        admin = db.scalars(
            select(Users).where(Users.email == admin_email)
        ).one()
        officer = db.scalars(
            select(Users).where(Users.email == officer_email)
        ).one()
        assignment_id = db.scalar(
            select(UserRoles.id).where(UserRoles.user_id == officer.id)
        )
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id

    try:
        response = client.get(
            "/api/v1/users", headers=auth(client, officer_email)
        )
        assert response.status_code == 200
        assert outside_email not in {
            row["email"] for row in response.json()
        }
    finally:
        with SessionLocal() as db:
            record = db.get(UserManagementDelegations, delegation_id)
            if record is not None:
                db.delete(record)
                db.commit()
