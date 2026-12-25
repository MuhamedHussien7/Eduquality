from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse, parse_qs

import pytest
from sqlalchemy import delete, select

from app.core.config import Settings
from app.core.database import SessionLocal
from app.models import AuditLogs, Programs, Roles, UserInvitations, UserManagementDelegations, UserRoles, Users
from app.services.account_management import (
    AccountManagementError, change_user_role, create_invited_user, grant_user_management_delegation,
    revoke_user_management_delegation, update_basic_details,
)
from app.services.user_management import UserManagementAccessError, get_user_management_context
from app.services.users import get_permission_codes
from tests.helpers import auth



def test_delegated_manager_receives_only_its_academic_scope(
    client, make_user, world, university_id
):
    admin_email = make_user("super_admin")
    admin_headers = auth(client, admin_email)
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id

    officer_headers = auth(client, officer_email)
    response = client.get(
        "/api/v1/user-management/academic-options", headers=officer_headers
    )
    assert response.status_code == 200
    payload = response.json()
    assert [row["id"] for row in payload["universities"]] == [university_id]
    assert [row["id"] for row in payload["faculties"]] == [world["faculty_id"]]
    department_ids = {row["id"] for row in payload["departments"]}
    assert all(row["faculty_id"] == world["faculty_id"] for row in payload["departments"])
    assert all(row["department_id"] in department_ids for row in payload["programs"])
    with SessionLocal() as db:
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()

def test_delegated_manager_does_not_see_accounts_with_mixed_role_assignments(
    client, make_user, world, university_id
):
    admin_email = make_user("super_admin")
    admin_headers = auth(client, admin_email)
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    target_email = make_user(
        "dept_head", faculty_id=world["faculty_id"], department_id=world["department_id"]
    )
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        target = db.scalars(select(Users).where(Users.email == target_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id
        dean_role = db.scalars(select(Roles).where(
            Roles.code == "dean", Roles.university_id.is_(None)
        )).one()
        db.add(UserRoles(
            user_id=target.id, role_id=dean_role.id, university_id=university_id,
            faculty_id=world["faculty_id"],
        ))
        db.commit()

    response = client.get("/api/v1/users", headers=auth(client, officer_email))
    assert response.status_code == 200
    assert target_email not in {row["email"] for row in response.json()}
    with SessionLocal() as db:
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()


def test_quality_officer_needs_explicit_delegation(make_user, world):
    email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        officer = db.scalars(select(Users).where(Users.email == email)).one()
        assert "user.manage" not in get_permission_codes(db, officer.id)
        with pytest.raises(UserManagementAccessError):
            get_user_management_context(db, officer.id)


def test_super_admin_can_grant_and_revoke_delegation(make_user, world, university_id):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(db, actor=admin, user_role_id=assignment_id)
        assert "user.manage" in get_permission_codes(db, officer.id)
        context = get_user_management_context(db, officer.id)
        assert context["faculty_ids_by_university"][university_id] == [world["faculty_id"]]
        delegation_id = delegation.id
        revoke_user_management_delegation(db, actor=admin, delegation_id=delegation_id)
        assert "user.manage" not in get_permission_codes(db, officer.id)
        with pytest.raises(UserManagementAccessError):
            get_user_management_context(db, officer.id)
        db.execute(delete(UserManagementDelegations).where(UserManagementDelegations.id == delegation_id))
        db.commit()


def test_stale_delegated_context_is_rejected_after_revocation(make_user, world, university_id):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    target_email = make_user(
        "dept_head", faculty_id=world["faculty_id"], department_id=world["department_id"]
    )
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        target = db.scalars(select(Users).where(Users.email == target_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id
        target_id = target.id
        stale_context = get_user_management_context(db, officer.id)

    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        revoke_user_management_delegation(
            db, actor=admin, delegation_id=delegation_id
        )

    try:
        with SessionLocal() as db:
            officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
            with pytest.raises(AccountManagementError, match="user_management_access_denied"):
                update_basic_details(
                    db, actor=officer, context=stale_context, user_id=target_id,
                    changes={"first_name": "Should Not Apply"},
                )
            with pytest.raises(AccountManagementError, match="user_management_access_denied"):
                create_invited_user(
                    db, actor=officer, context=stale_context,
                    email="stale.delegation@example.com", first_name="Stale",
                    last_name="Delegation", phone=None, role_code="dept_head",
                    university_id=university_id, faculty_id=world["faculty_id"],
                    department_id=world["department_id"], program_id=None,
                )
    finally:
        with SessionLocal() as db:
            db.execute(delete(UserManagementDelegations).where(
                UserManagementDelegations.id == delegation_id
            ))
            db.commit()


def test_stale_super_admin_context_is_rejected_after_demotion(
    make_user, world, university_id
):
    admin_email = make_user("super_admin")
    second_admin_email = make_user("super_admin")
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        second_admin = db.scalars(
            select(Users).where(Users.email == second_admin_email)
        ).one()
        stale_context = get_user_management_context(db, admin.id)

    with SessionLocal() as db:
        second_admin = db.scalars(
            select(Users).where(Users.email == second_admin_email)
        ).one()
        target = db.scalars(select(Users).where(Users.email == admin_email)).one()
        change_user_role(
            db, actor=second_admin,
            context=get_user_management_context(db, second_admin.id),
            user_id=target.id, role_code="dean", university_id=university_id,
            faculty_id=world["faculty_id"], department_id=None, program_id=None,
        )

    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        with pytest.raises(AccountManagementError, match="super_admin_required"):
            create_invited_user(
                db, actor=admin, context=stale_context,
                email="stale.superadmin@example.com", first_name="Stale",
                last_name="Admin", phone=None, role_code="dept_head",
                university_id=university_id, faculty_id=world["faculty_id"],
                department_id=world["department_id"], program_id=None,
            )


def test_delegation_rejects_self_delegation(make_user, world, university_id):
    email = make_user("super_admin")
    with SessionLocal() as db:
        officer = db.scalars(select(Users).where(Users.email == email)).one()
        quality_role = db.scalars(select(Roles).where(
            Roles.code == "quality_officer", Roles.university_id.is_(None)
        )).one()
        assignment = UserRoles(
            user_id=officer.id, role_id=quality_role.id,
            university_id=university_id, faculty_id=world["faculty_id"],
        )
        db.add(assignment)
        db.commit()
        assignment_id = assignment.id
        with pytest.raises(AccountManagementError, match="invalid_quality_officer_assignment"):
            grant_user_management_delegation(db, actor=officer, user_role_id=assignment_id)


def _remove_invited_account(email: str) -> None:
    with SessionLocal() as db:
        user = db.scalars(select(Users).where(Users.email == email)).first()
        if user:
            db.execute(delete(UserInvitations).where(UserInvitations.user_id == user.id))
            db.execute(delete(Users).where(Users.id == user.id))
            db.commit()


def test_invitation_creates_inactive_account_and_acceptance_activates(
    client, make_user, world, university_id, monkeypatch
):
    admin = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = "invited.dept.head@example.com"
    try:
        response = client.post("/api/v1/users", headers=admin, json={
            "email": email, "first_name": "Invited", "last_name": "Head",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert response.status_code == 201
        assert response.json()["is_active"] is False
        assert response.json()["is_verified"] is False
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": "SecureTestPassword123",
        })
        assert accepted.status_code == 204
        with SessionLocal() as db:
            user = db.scalars(select(Users).where(Users.email == email)).one()
            assert user.is_active is True
            assert user.is_verified is True
    finally:
        _remove_invited_account(email)


def test_invitation_token_is_single_use(client, make_user, world, university_id, monkeypatch):
    admin = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = "single.use@example.com"
    try:
        response = client.post("/api/v1/users", headers=admin, json={
            "email": email, "first_name": "Single", "last_name": "Use",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert response.status_code == 201
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        payload = {"token": token, "password": "SecureTestPassword123"}
        assert client.post("/api/v1/users/invitations/accept", json=payload).status_code == 204
        assert client.post("/api/v1/users/invitations/accept", json=payload).status_code == 400
    finally:
        _remove_invited_account(email)



def test_deactivating_delegated_quality_officer_revokes_user_management_access(
    client, make_user, world
):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    admin_headers = auth(client, admin_email)
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id
        officer_id = officer.id
        assert "user.manage" in get_permission_codes(db, officer.id)

    response = client.patch(
        f"/api/v1/users/{officer_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert response.status_code == 200

    with SessionLocal() as db:
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        delegation = db.get(UserManagementDelegations, delegation_id)
        assert officer.is_active is False
        assert delegation.is_active is False
        assert delegation.revoked_at is not None
        assert "user.manage" not in get_permission_codes(db, officer.id)
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()



def test_user_names_cannot_be_cleared_or_set_to_whitespace(client, make_user, world, university_id):
    admin_email = make_user("super_admin")
    target_email = make_user(
        "dept_head", faculty_id=world["faculty_id"], department_id=world["department_id"]
    )
    admin_headers = auth(client, admin_email)
    with SessionLocal() as db:
        target = db.scalars(select(Users).where(Users.email == target_email)).one()
        target_id = target.id

    null_name = client.patch(
        f"/api/v1/users/{target_id}", headers=admin_headers, json={"first_name": None}
    )
    blank_name = client.patch(
        f"/api/v1/users/{target_id}", headers=admin_headers, json={"last_name": "   "}
    )
    assert null_name.status_code == 422
    assert blank_name.status_code == 422

    blank_invitation_name = client.post(
        "/api/v1/users",
        headers=admin_headers,
        json={
            "email": "blank.invitation.name@example.com",
            "first_name": "   ",
            "last_name": "Valid",
            "role_code": "dept_head",
            "university_id": university_id,
            "faculty_id": world["faculty_id"],
            "department_id": world["department_id"],
        },
    )
    assert blank_invitation_name.status_code == 422

    with SessionLocal() as db:
        target = db.get(Users, target_id)
        assert target.first_name == "Test"
        assert target.last_name == "User"



def test_delegated_manager_only_receives_assignable_roles(client, make_user, world):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id

    response = client.get("/api/v1/roles", headers=auth(client, officer_email))
    assert response.status_code == 200
    role_codes = {row["code"] for row in response.json()}
    assert role_codes == {"student", "faculty_member", "dept_head"}

    with SessionLocal() as db:
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()

def test_deactivating_pending_invitation_revokes_acceptance(client, make_user, world, university_id, monkeypatch):
    admin_headers = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = "deactivated.pending@example.com"
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Pending", "last_name": "Invite",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert created.status_code == 201
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        user_id = created.json()["id"]

        deactivated = client.patch(
            f"/api/v1/users/{user_id}/status",
            headers=admin_headers,
            json={"is_active": False},
        )
        assert deactivated.status_code == 200

        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": "SecureTestPassword123",
        })
        assert accepted.status_code == 400
        with SessionLocal() as db:
            invitation = db.scalars(
                select(UserInvitations).where(UserInvitations.user_id == user_id)
            ).one()
            assert invitation.revoked_at is not None
            user = db.get(Users, user_id)
            assert user.is_active is False
            assert user.is_verified is False
    finally:
        _remove_invited_account(email)

def test_resending_invitation_invalidates_previous_token(client, make_user, world, university_id, monkeypatch):
    admin_headers = auth(client, make_user("super_admin"))
    delivered = []
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.append(kwargs),
    )
    email = "resend.invitation@example.com"
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Resend", "last_name": "Invite",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert created.status_code == 201
        user_id = created.json()["id"]
        first_token = parse_qs(urlparse(delivered[-1]["invitation_url"]).query)["token"][0]

        resent = client.post(
            f"/api/v1/users/{user_id}/invitations/resend", headers=admin_headers
        )
        assert resent.status_code == 202
        second_token = parse_qs(urlparse(delivered[-1]["invitation_url"]).query)["token"][0]
        assert first_token != second_token

        assert client.post("/api/v1/users/invitations/accept", json={
            "token": first_token, "password": "SecureTestPassword123",
        }).status_code == 400
        assert client.post("/api/v1/users/invitations/accept", json={
            "token": second_token, "password": "SecureTestPassword123",
        }).status_code == 204
    finally:
        _remove_invited_account(email)


def test_cancelling_invitation_prevents_acceptance(client, make_user, world, university_id, monkeypatch):
    admin_headers = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = "cancel.invitation@example.com"
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Cancel", "last_name": "Invite",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert created.status_code == 201
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        invitation_id = created.json()["pending_invitation_id"]
        user_id = created.json()["id"]

        cancelled = client.delete(
            f"/api/v1/users/{user_id}/invitations/{invitation_id}",
            headers=admin_headers,
        )
        assert cancelled.status_code == 204
        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": "SecureTestPassword123",
        })
        assert accepted.status_code == 400
        with SessionLocal() as db:
            user = db.get(Users, user_id)
            assert user.is_active is False
            assert user.is_verified is False
    finally:
        _remove_invited_account(email)

def test_student_and_employee_identifiers_cannot_be_blank(
    client, make_user, world, university_id
):
    admin_headers = auth(client, make_user("super_admin"))
    with SessionLocal() as db:
        program_id = db.scalar(select(Programs.id).where(Programs.code == world["prog"]))
    student = client.post("/api/v1/users", headers=admin_headers, json={
        "email": "blank.student.code@example.com",
        "first_name": "Blank", "last_name": "Student",
        "role_code": "student", "university_id": university_id,
        "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        "program_id": program_id, "student_code": "   ",
    })
    faculty_member = client.post("/api/v1/users", headers=admin_headers, json={
        "email": "blank.employee.code@example.com",
        "first_name": "Blank", "last_name": "Employee",
        "role_code": "faculty_member", "university_id": university_id,
        "faculty_id": world["faculty_id"], "employee_code": "   ",
    })
    assert student.status_code == 422
    assert faculty_member.status_code == 422




def test_expired_invitation_cannot_be_accepted(client, make_user, world, university_id, monkeypatch):
    admin_headers = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = "expired.invitation@example.com"
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Expired", "last_name": "Invite",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert created.status_code == 201
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        user_id = created.json()["id"]

        with SessionLocal() as db:
            invitation = db.scalars(
                select(UserInvitations).where(UserInvitations.user_id == user_id)
            ).one()
            invitation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": "SecureTestPassword123",
        })
        assert accepted.status_code == 400
        with SessionLocal() as db:
            user = db.get(Users, user_id)
            assert user.is_active is False
            assert user.is_verified is False
    finally:
        _remove_invited_account(email)



def test_invitation_ttl_must_be_positive():
    with pytest.raises(ValueError):
        Settings(invitation_ttl_hours=0)
    with pytest.raises(ValueError):
        Settings(invitation_ttl_hours=-1)


def test_delegated_manager_cannot_access_delegation_administration(
    client, make_user, world
):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id

    headers = auth(client, officer_email)
    assert client.get("/api/v1/user-management/delegations", headers=headers).status_code == 403
    assert client.post(
        "/api/v1/user-management/delegations",
        headers=headers,
        json={"user_role_id": assignment_id},
    ).status_code == 403
    assert client.delete(
        f"/api/v1/user-management/delegations/{delegation_id}", headers=headers
    ).status_code == 403

    with SessionLocal() as db:
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()


def test_delegated_manager_cannot_assign_privileged_role(
    client, make_user, world
):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    target_email = make_user(
        "dept_head", faculty_id=world["faculty_id"], department_id=world["department_id"]
    )
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        target = db.scalars(select(Users).where(Users.email == target_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id
        target_id = target.id

    response = client.patch(
        f"/api/v1/users/{target_id}/role",
        headers=auth(client, officer_email),
        json={
            "role_code": "dean",
            "university_id": world["faculty_id"],
            "faculty_id": world["faculty_id"],
        },
    )
    assert response.status_code == 403

    with SessionLocal() as db:
        target = db.get(Users, target_id)
        assert target is not None
        role_codes = set(db.scalars(
            select(Roles.code).join(UserRoles, UserRoles.role_id == Roles.id)
            .where(UserRoles.user_id == target.id)
        ).all())
        assert "dept_head" in role_codes
        assert "dean" not in role_codes
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()


def test_invitation_email_failure_revokes_token_and_keeps_account_inactive(
    client, make_user, world, university_id, monkeypatch
):
    from app.services.invitation_email import InvitationEmailError

    admin_headers = auth(client, make_user("super_admin"))
    email = "delivery.failure@example.com"

    def fail_delivery(**kwargs):
        raise InvitationEmailError("invitation_email_delivery_failed")

    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email", fail_delivery
    )
    try:
        response = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Delivery", "last_name": "Failure",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert response.status_code == 503

        with SessionLocal() as db:
            user = db.scalars(select(Users).where(Users.email == email)).one()
            invitation = db.scalars(
                select(UserInvitations).where(UserInvitations.user_id == user.id)
            ).one()
            assert user.is_active is False
            assert user.is_verified is False
            assert invitation.revoked_at is not None
            assert invitation.accepted_at is None
    finally:
        _remove_invited_account(email)


def test_delegated_manager_cannot_see_accounts_in_another_faculty(
    client, make_user, world, university_id
):
    admin_email = make_user("super_admin")
    admin_headers = auth(client, admin_email)
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    other_tag = "T_OUT_" + __import__("uuid").uuid4().hex[:6]
    other_faculty = client.post(
        "/api/v1/faculties",
        headers=admin_headers,
        json={"university_id": university_id, "name": "كلية أخرى", "code": other_tag},
    )
    assert other_faculty.status_code == 201
    other_department = client.post(
        "/api/v1/departments",
        headers=admin_headers,
        json={"faculty_id": other_faculty.json()["id"], "name": "قسم آخر", "code": other_tag + "D"},
    )
    assert other_department.status_code == 201
    other_email = make_user(
        "dept_head",
        faculty_id=other_faculty.json()["id"],
        department_id=other_department.json()["id"],
    )

    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        delegation_id = delegation.id

    response = client.get("/api/v1/users", headers=auth(client, officer_email))
    assert response.status_code == 200
    assert other_email not in {row["email"] for row in response.json()}

    with SessionLocal() as db:
        db.execute(delete(UserManagementDelegations).where(
            UserManagementDelegations.id == delegation_id
        ))
        db.commit()

def test_expired_invitation_is_not_reported_as_pending(
    client, make_user, world, university_id, monkeypatch
):
    admin_headers = auth(client, make_user("super_admin"))
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: None,
    )
    email = "expired.pending@example.com"
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email, "first_name": "Expired", "last_name": "Invite",
            "role_code": "dept_head", "university_id": university_id,
            "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        })
        assert created.status_code == 201
        user_id = created.json()["id"]
        assert created.json()["pending_invitation_id"] is not None

        with SessionLocal() as db:
            invitation = db.scalars(
                select(UserInvitations).where(UserInvitations.user_id == user_id)
            ).one()
            invitation.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
            db.commit()

        response = client.get("/api/v1/users", headers=admin_headers)
        assert response.status_code == 200
        user = next(row for row in response.json() if row["id"] == user_id)
        assert user["pending_invitation_id"] is None
    finally:
        _remove_invited_account(email)



def test_super_admin_cannot_manage_own_account(client, make_user):
    admin_email = make_user("super_admin")
    admin_headers = auth(client, admin_email)
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        admin_id = admin.id

    response = client.patch(
        f"/api/v1/users/{admin_id}/status",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "cannot_manage_self"

    with SessionLocal() as db:
        admin = db.get(Users, admin_id)
        assert admin is not None
        assert admin.is_active is True


def test_invitation_creation_and_deactivation_are_audited(
    client, make_user, world, university_id, monkeypatch
):
    admin_email = make_user("super_admin")
    admin_headers = auth(client, admin_email)
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: None,
    )
    email = f"audit_{__import__('uuid').uuid4().hex[:10]}@eduquality-test.com"
    user_id = None
    try:
        created = client.post("/api/v1/users", headers=admin_headers, json={
            "email": email,
            "first_name": "Audit",
            "last_name": "Target",
            "role_code": "dept_head",
            "university_id": university_id,
            "faculty_id": world["faculty_id"],
            "department_id": world["department_id"],
        })
        assert created.status_code == 201, created.text
        user_id = created.json()["id"]

        deactivated = client.patch(
            f"/api/v1/users/{user_id}/status",
            headers=admin_headers,
            json={"is_active": False},
        )
        assert deactivated.status_code == 200, deactivated.text

        with SessionLocal() as db:
            actor = db.scalars(select(Users).where(Users.email == admin_email)).one()
            events = db.scalars(
                select(AuditLogs).where(
                    AuditLogs.user_id == actor.id,
                    AuditLogs.entity_id == user_id,
                    AuditLogs.entity_type == "user",
                    AuditLogs.action.in_(["user.invitation.create", "user.deactivate"]),
                )
            ).all()
            assert {event.action for event in events} == {
                "user.invitation.create",
                "user.deactivate",
            }
    finally:
        _remove_invited_account(email)
