import uuid

from sqlalchemy import delete

from app.core.database import SessionLocal
from app.models import Users
from tests.helpers import PASSWORD, auth, login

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


def test_admin_creates_user_and_lists_it(client, make_user, university_id):
    admin = make_user("super_admin")
    h = auth(client, admin)
    new_email = f"n_{uuid.uuid4().hex[:8]}@eduquality-test.com"
    body = {"email": new_email, "password": PASSWORD, "first_name": "Sara", "last_name": "Ali",
            "role_code": "student", "university_id": university_id}
    r = client.post("/api/v1/users", json=body, headers=h)
    try:
        assert r.status_code == 201, r.text
        assert r.json()["role_codes"] == ["student"]
        assert client.post("/api/v1/users", json=body, headers=h).status_code == 409  # duplicate
        assert new_email in [u["email"] for u in client.get("/api/v1/users", headers=h).json()]
        assert login(client, new_email).status_code == 200
    finally:
        with SessionLocal() as db:
            db.execute(delete(Users).where(Users.email == new_email))
            db.commit()


def test_scoped_role_needs_scope_id(client, make_user, university_id):
    admin = make_user("super_admin")
    body = {"email": f"s_{uuid.uuid4().hex[:8]}@eduquality-test.com", "password": PASSWORD,
            "first_name": "A", "last_name": "B", "role_code": "dean", "university_id": university_id}
    r = client.post("/api/v1/users", json=body, headers=auth(client, admin))
    assert r.status_code == 422 and r.json()["detail"] == "scope_required"


def test_short_password_rejected(client, make_user, university_id):
    admin = make_user("super_admin")
    body = {"email": "x@eduquality-test.com", "password": "short", "first_name": "A", "last_name": "B",
            "role_code": "student", "university_id": university_id}
    assert client.post("/api/v1/users", json=body, headers=auth(client, admin)).status_code == 422
