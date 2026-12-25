import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.core.config import get_settings

if not get_settings().postgres_db.endswith(("_test", "_testing")):
    raise RuntimeError(
        "Backend tests require a dedicated test database. "
        "Set POSTGRES_DB to a name ending in _test or _testing."
    )

from app.core.database import SessionLocal
from app.main import app
from app.models import Universities, Users
from app.services.users import create_user
from tests.helpers import PASSWORD, auth


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def university_id():
    with SessionLocal() as db:
        return db.scalars(select(Universities.id).where(Universities.code == "BSU")).one()


@pytest.fixture()
def make_user(university_id):
    created = []

    def _make(role_code, **scope):
        email = f"t_{uuid.uuid4().hex[:8]}@eduquality-test.com"
        with SessionLocal() as db:
            u = create_user(db, email=email, password=PASSWORD, first_name="Test", last_name="User",
                            role_code=role_code, university_id=university_id, **scope)
            created.append(u.id)
        return email

    yield _make
    with SessionLocal() as db:
        db.execute(delete(Users).where(Users.id.in_(created)))
        db.commit()


@pytest.fixture()
def world(client, make_user, university_id):
    """A faculty / department / program / year / semester to import against."""
    tag = "T_" + uuid.uuid4().hex[:5]
    admin = auth(client, make_user("super_admin"))
    h = admin
    f = client.post("/api/v1/faculties", headers=h, json={"university_id": university_id, "name": "ك", "code": tag}).json()
    d = client.post("/api/v1/departments", headers=h, json={"faculty_id": f["id"], "name": "ق", "code": tag + "D"}).json()
    p = client.post("/api/v1/programs", headers=h, json={"department_id": d["id"], "name": "ب", "code": tag + "P"}).json()
    y = client.post("/api/v1/academic-years", headers=h, json={"university_id": university_id, "name": tag + "Y",
                    "start_date": "2090-09-01", "end_date": "2091-06-30"}).json()
    client.post("/api/v1/semesters", headers=h, json={"academic_year_id": y["id"], "name": "الفصل الثاني",
                "start_date": "2091-02-01", "end_date": "2091-06-01"})
    yield {"tag": tag, "h": h, "faculty_id": f["id"], "department_id": d["id"], "program_id": p["id"], "dept": tag + "D", "prog": tag + "P", "year": tag + "Y", "sem": "الفصل الثاني"}
    with SessionLocal() as db:
        db.execute(text("DELETE FROM feedback WHERE survey_id IN (SELECT id FROM surveys WHERE title LIKE '%T\\_%')"))
        db.execute(text("DELETE FROM survey_analysis_runs WHERE survey_id IN (SELECT id FROM surveys WHERE title LIKE '%T\\_%')"))
        db.execute(text("DELETE FROM generated_reports WHERE title LIKE '%T\\_%'"))
        db.execute(text("DELETE FROM surveys WHERE title LIKE '%T\\_%'"))
        db.execute(text("DELETE FROM users WHERE email LIKE 't\\_%@students.invalid'"))
        db.execute(text("DELETE FROM courses WHERE course_code LIKE 'T\\_%'"))
        db.execute(text("DELETE FROM faculties WHERE code LIKE 'T\\_%'"))
        db.execute(text("DELETE FROM academic_years WHERE name LIKE 'T\\_%'"))
        db.commit()
