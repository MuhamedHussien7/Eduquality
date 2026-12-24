from urllib.parse import urlparse, parse_qs

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import UserManagementDelegations, UserRoles, Users
from app.services.account_management import (
    AccountManagementError,
    grant_user_management_delegation,
    revoke_user_management_delegation,
)
from app.services.user_management import get_user_management_context
from app.services.users import get_permission_codes
from tests.helpers import auth


def test_quality_officer_needs_explicit_delegation(make_user, world):
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assert "user.manage" not in get_permission_codes(db, officer.id)
        with pytest.raises(Exception):
            get_user_management_context(db, officer.id)


def test_super_admin_can_grant_and_revoke_delegation(make_user, world):
    admin_email = make_user("super_admin")
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        admin = db.scalars(select(Users).where(Users.email == admin_email)).one()
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(
            select(UserRoles.id).where(UserRoles.user_id == officer.id)
        )
        delegation = grant_user_management_delegation(
            db, actor=admin, user_role_id=assignment_id
        )
        assert "user.manage" in get_permission_codes(db, officer.id)
        context = get_user_management_context(db, officer.id)
        assert context["faculty_ids_by_university"][world["university_id"]] == [world["faculty_id"]]
        revoke_user_management_delegation(db, actor=admin, delegation_id=delegation.id)
        assert "user.manage" not in get_permission_codes(db, officer.id)
        with pytest.raises(Exception):
            get_user_management_context(db, officer.id)


def test_delegation_rejects_self_delegation(make_user, world):
    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    with SessionLocal() as db:
        officer = db.scalars(select(Users).where(Users.email == officer_email)).one()
        assignment_id = db.scalar(select(UserRoles.id).where(UserRoles.user_id == officer.id))
        with pytest.raises(AccountManagementError, match="invalid_quality_officer_assignment"):
            grant_user_management_delegation(db, actor=officer, user_role_id=assignment_id)


def test_invitation_creates_inactive_account_and_acceptance_activates(
    client, make_user, world, monkeypatch
):
    admin = auth(client, make_user("super_admin"))
    delivered = {}

    def fake_send(**kwargs):
        delivered.update(kwargs)

    monkeypatch.setattr("app.services.account_management.send_invitation_email", fake_send)
    response = client.post(
        "/api/v1/users",
        headers=admin,
        json={
            "email": "invited.dept.head@example.com",
            "first_name": "Invited",
            "last_name": "Head",
            "role_code": "dept_head",
            "university_id": world["university_id"],
            "faculty_id": world["faculty_id"],
            "department_id": world["department_id"],
        },
    )
    assert response.status_code == 201
    assert response.json()["is_active"] is False
    assert response.json()["is_verified"] is False

    token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
    accepted = client.post(
        "/api/v1/users/invitations/accept",
        json={"token": token, "password": "SecureTestPassword123"},
    )
    assert accepted.status_code == 204

    with SessionLocal() as db:
        user = db.scalars(
            select(Users).where(Users.email == "invited.dept.head@example.com")
        ).one()
        assert user.is_active is True
        assert user.is_verified is True


def test_invitation_token_is_single_use(client, make_user, world, monkeypatch):
    admin = auth(client, make_user("super_admin"))
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    response = client.post(
        "/api/v1/users",
        headers=admin,
        json={
            "email": "single.use@example.com",
            "first_name": "Single",
            "last_name": "Use",
            "role_code": "dept_head",
            "university_id": world["university_id"],
            "faculty_id": world["faculty_id"],
            "department_id": world["department_id"],
        },
    )
    assert response.status_code == 201
    token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
    payload = {"token": token, "password": "SecureTestPassword123"}
    assert client.post("/api/v1/users/invitations/accept", json=payload).status_code == 204
    assert client.post("/api/v1/users/invitations/accept", json=payload).status_code == 400
