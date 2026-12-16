import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from app.core.database import SessionLocal
from app.main import app
from app.models import Universities, Users
from app.services.users import create_user
from tests.helpers import PASSWORD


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
