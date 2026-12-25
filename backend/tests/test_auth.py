import uuid

from sqlalchemy import delete, select

from app.core.database import SessionLocal
from app.models import UserInvitations, Users
from tests.helpers import PASSWORD, auth, login
from urllib.parse import parse_qs, urlparse
from sqlalchemy import select
import app.api.v1.auth as auth_module
from app.models import GoogleLoginCode
from app.services.google_login_codes import create_google_login_code
from datetime import datetime, timedelta, timezone

def test_login_success_and_me(client, make_user):
    email = make_user("super_admin")
    r = login(client, email.upper())  # email match is case-insensitive
    assert r.status_code == 200
    me = client.get("/api/v1/auth/me", headers=auth(client, email)).json()
    assert me["email"] == email
    assert me["roles"][0]["code"] == "super_admin"
    assert "user.manage" in me["permissions"]


def test_login_wrong_password(client, make_user):
    email = make_user("student")
    assert login(client, email, "wrong-password").status_code == 401
    assert login(client, "nobody@eduquality-test.com").status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/v1/auth/me").status_code == 401
    bad = {"Authorization": "Bearer not-a-real-token"}
    assert client.get("/api/v1/auth/me", headers=bad).status_code == 401


def test_student_cannot_manage_users(client, make_user):
    email = make_user("student")
    h = auth(client, email)
    assert client.get("/api/v1/users", headers=h).status_code == 403
    assert client.get("/api/v1/roles", headers=h).status_code == 403


def test_admin_creates_user_and_lists_it(client, make_user, world, university_id, monkeypatch):
    admin = make_user("super_admin")
    h = auth(client, admin)
    new_email = f"n_{uuid.uuid4().hex[:8]}@eduquality-test.com"
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    body = {
        "email": new_email, "first_name": "Sara", "last_name": "Ali",
        "role_code": "student", "university_id": university_id,
        "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        "program_id": world["program_id"],
        "student_code": f"ST-{uuid.uuid4().hex[:10]}",
    }
    r = client.post("/api/v1/users", json=body, headers=h)
    try:
        assert r.status_code == 201, r.text
        assert r.json()["role_codes"] == ["student"]
        assert r.json()["is_active"] is False
        assert r.json()["pending_invitation_id"] is not None
        assert client.post("/api/v1/users", json=body, headers=h).status_code == 409
        assert new_email in [u["email"] for u in client.get("/api/v1/users", headers=h).json()]
        assert login(client, new_email).status_code == 401
        token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": PASSWORD,
        })
        assert accepted.status_code == 204
        assert login(client, new_email).status_code == 200
    finally:
        with SessionLocal() as db:
            user_ids = select(Users.id).where(Users.email == new_email)
            db.execute(delete(UserInvitations).where(UserInvitations.user_id.in_(user_ids)))
            db.execute(delete(Users).where(Users.email == new_email))
            db.commit()


def test_scoped_role_needs_scope_id(client, make_user, university_id):
    admin = make_user("super_admin")
    body = {
        "email": f"s_{uuid.uuid4().hex[:8]}@eduquality-test.com",
        "first_name": "A", "last_name": "B",
        "role_code": "dean", "university_id": university_id,
    }
    r = client.post("/api/v1/users", json=body, headers=auth(client, admin))
    assert r.status_code == 422 and r.json()["detail"] == "faculty_required"


def test_short_password_rejected_when_accepting_invitation(
    client, make_user, world, university_id, monkeypatch
):
    admin = make_user("super_admin")
    delivered = {}
    monkeypatch.setattr(
        "app.services.account_management.send_invitation_email",
        lambda **kwargs: delivered.update(kwargs),
    )
    email = f"short_password_{uuid.uuid4().hex[:8]}@eduquality-test.com"
    response = client.post("/api/v1/users", headers=auth(client, admin), json={
        "email": email, "first_name": "A", "last_name": "B",
        "role_code": "student", "university_id": university_id,
        "faculty_id": world["faculty_id"], "department_id": world["department_id"],
        "program_id": world["program_id"],
        "student_code": f"ST-{uuid.uuid4().hex[:10]}",
    })
    assert response.status_code == 201
    token = parse_qs(urlparse(delivered["invitation_url"]).query)["token"][0]
    try:
        accepted = client.post("/api/v1/users/invitations/accept", json={
            "token": token, "password": "short",
        })
        assert accepted.status_code == 422
    finally:
        with SessionLocal() as db:
            user_ids = select(Users.id).where(Users.email == email)
            db.execute(delete(UserInvitations).where(UserInvitations.user_id.in_(user_ids)))
            db.execute(delete(Users).where(Users.email == email))
            db.commit()


def test_google_login_rejects_unregistered_user(client, monkeypatch):
    email = f"unknown_{uuid.uuid4().hex[:8]}@eduquality-test.com"

    async def fake_authorize_access_token(request):
        return {
            "userinfo": {
                "email": email,
                "email_verified": True,
                "sub": "google-test-sub",
            }
        }

    monkeypatch.setattr(
        auth_module.oauth.google,
        "authorize_access_token",
        fake_authorize_access_token,
    )

    response = client.get(
        "/api/v1/auth/google/callback",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert "error=account_not_found" in response.headers["location"]

    with SessionLocal() as db:
        user = db.query(Users).filter(Users.email == email).first()
        assert user is None

def test_google_login_rejects_unverified_email(client, monkeypatch):
    email = f"unverified_{uuid.uuid4().hex[:8]}@eduquality-test.com"

    async def fake_authorize_access_token(request):
        return {
            "userinfo": {
                "email": email,
                "email_verified": False,
                "sub": "google-unverified-sub",
            }
        }

    monkeypatch.setattr(
        auth_module.oauth.google,
        "authorize_access_token",
        fake_authorize_access_token,
    )

    response = client.get(
        "/api/v1/auth/google/callback",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert "error=google_account_not_verified" in response.headers["location"]

    with SessionLocal() as db:
        user = db.query(Users).filter(Users.email == email).first()
        assert user is None

def test_google_login_rejects_inactive_user(client, make_user, monkeypatch):
    email = make_user("student")

    with SessionLocal() as db:
        user = db.query(Users).filter(Users.email == email).first()
        user.is_active = False
        db.commit()

    async def fake_authorize_access_token(request):
        return {
            "userinfo": {
                "email": email,
                "email_verified": True,
                "sub": "google-inactive-sub",
            }
        }

    monkeypatch.setattr(
        auth_module.oauth.google,
        "authorize_access_token",
        fake_authorize_access_token,
    )

    response = client.get(
        "/api/v1/auth/google/callback",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert "error=account_not_found" in response.headers["location"]

def test_google_login_rejects_expired_code(client, make_user):
    email = make_user("student")

    with SessionLocal() as db:
        user = db.query(Users).filter(Users.email == email).first()
        code = create_google_login_code(db, user.id)

        login_code = (
            db.query(GoogleLoginCode)
            .filter(GoogleLoginCode.user_id == user.id)
            .first()
        )
        login_code.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    response = client.post(
        "/api/v1/auth/google/exchange",
        json={"code": code},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "invalid_or_expired_google_code"

def test_google_login_code_can_only_be_used_once(client, make_user):
    email = make_user("student")

    with SessionLocal() as db:
        user = db.query(Users).filter(Users.email == email).first()
        code = create_google_login_code(db, user.id)

    first_response = client.post(
        "/api/v1/auth/google/exchange",
        json={"code": code},
    )

    assert first_response.status_code == 200
    assert "access_token" in first_response.json()

    second_response = client.post(
        "/api/v1/auth/google/exchange",
        json={"code": code},
    )

    assert second_response.status_code == 401
    assert second_response.json()["detail"] == "invalid_or_expired_google_code"