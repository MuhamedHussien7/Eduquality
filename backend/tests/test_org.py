import uuid

import pytest
from sqlalchemy import text

from app.core.database import SessionLocal
from tests.helpers import auth

API = "/api/v1"


@pytest.fixture(autouse=True)
def cleanup():
    yield
    with SessionLocal() as db:  # cascades to departments / programs / semesters
        db.execute(text("DELETE FROM faculties WHERE code LIKE 'T\\_%'"))
        db.execute(text("DELETE FROM academic_years WHERE name LIKE 'T\\_%'"))
        db.execute(text("DELETE FROM audit_logs WHERE entity_type IN "
                        "('faculty','department','program','academic_year','semester')"))
        db.commit()


def code():
    return "T_" + uuid.uuid4().hex[:6]


@pytest.fixture()
def admin(client, make_user):
    return auth(client, make_user("super_admin"))


def mk_faculty(client, h, university_id, c=None):
    r = client.post(f"{API}/faculties", headers=h,
                    json={"university_id": university_id, "name": "كلية تجريبية", "code": c or code()})
    assert r.status_code == 201, r.text
    return r.json()


def test_faculty_department_program_tree(client, admin, university_id):
    f = mk_faculty(client, admin, university_id)
    d = client.post(f"{API}/departments", headers=admin,
                    json={"faculty_id": f["id"], "name": "نظم المعلومات", "code": code()})
    assert d.status_code == 201
    p = client.post(f"{API}/programs", headers=admin,
                    json={"department_id": d.json()["id"], "name": "برنامج", "code": code(),
                          "degree_type": "Bachelor", "duration_years": 4})
    assert p.status_code == 201 and p.json()["duration_years"] == 4
    deps = client.get(f"{API}/departments?faculty_id={f['id']}", headers=admin).json()
    assert [x["id"] for x in deps] == [d.json()["id"]]


def test_duplicate_code_is_409(client, admin, university_id):
    c = code()
    mk_faculty(client, admin, university_id, c)
    r = client.post(f"{API}/faculties", headers=admin,
                    json={"university_id": university_id, "name": "x", "code": c})
    assert r.status_code == 409 and r.json()["detail"] == "duplicate"


def test_unknown_parent_is_422(client, admin):
    r = client.post(f"{API}/departments", headers=admin,
                    json={"faculty_id": 99999999, "name": "x", "code": code()})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_reference"


def test_update_partial(client, admin, university_id):
    f = mk_faculty(client, admin, university_id)
    r = client.patch(f"{API}/faculties/{f['id']}", headers=admin, json={"name": "اسم جديد"})
    assert r.status_code == 200 and r.json()["name"] == "اسم جديد" and r.json()["code"] == f["code"]
    assert client.patch(f"{API}/faculties/99999999", headers=admin, json={"name": "x"}).status_code == 404


def test_cannot_delete_with_children_then_can(client, admin, university_id):
    f = mk_faculty(client, admin, university_id)
    d = client.post(f"{API}/departments", headers=admin,
                    json={"faculty_id": f["id"], "name": "قسم", "code": code()}).json()
    r = client.delete(f"{API}/faculties/{f['id']}", headers=admin)
    assert r.status_code == 409 and r.json()["detail"] == "has_children"
    assert client.delete(f"{API}/departments/{d['id']}", headers=admin).status_code == 204
    assert client.delete(f"{API}/faculties/{f['id']}", headers=admin).status_code == 204


def test_student_can_read_but_not_write(client, make_user, university_id, admin):
    f = mk_faculty(client, admin, university_id)
    h = auth(client, make_user("student"))
    assert client.get(f"{API}/faculties", headers=h).status_code == 200
    body = {"university_id": university_id, "name": "x", "code": code()}
    assert client.post(f"{API}/faculties", headers=h, json=body).status_code == 403
    assert client.patch(f"{API}/faculties/{f['id']}", headers=h, json={"name": "x"}).status_code == 403
    assert client.delete(f"{API}/faculties/{f['id']}", headers=h).status_code == 403
    assert client.get(f"{API}/faculties").status_code == 401  # not logged in


def test_only_one_current_academic_year(client, admin, university_id):
    def year(name, current):
        r = client.post(f"{API}/academic-years", headers=admin, json={
            "university_id": university_id, "name": name, "start_date": "2090-09-01",
            "end_date": "2091-06-30", "is_current": current})
        assert r.status_code == 201, r.text
        return r.json()

    a, b = year(code(), True), year(code(), True)
    years = {y["id"]: y for y in client.get(f"{API}/academic-years?university_id={university_id}", headers=admin).json()}
    assert years[b["id"]]["is_current"] is True and years[a["id"]]["is_current"] is False
    # switch back through PATCH
    client.patch(f"{API}/academic-years/{a['id']}", headers=admin, json={"is_current": True})
    years = {y["id"]: y for y in client.get(f"{API}/academic-years?university_id={university_id}", headers=admin).json()}
    assert years[a["id"]]["is_current"] is True and years[b["id"]]["is_current"] is False
    # leave the seeded state clean: nothing is current any more
    client.patch(f"{API}/academic-years/{a['id']}", headers=admin, json={"is_current": False})


def test_semester_dates_validated(client, admin, university_id):
    y = client.post(f"{API}/academic-years", headers=admin, json={
        "university_id": university_id, "name": code(), "start_date": "2090-09-01",
        "end_date": "2091-06-30"}).json()
    ok = client.post(f"{API}/semesters", headers=admin, json={
        "academic_year_id": y["id"], "name": "الفصل الأول", "start_date": "2090-09-15", "end_date": "2091-01-20"})
    assert ok.status_code == 201
    bad = client.post(f"{API}/semesters", headers=admin, json={
        "academic_year_id": y["id"], "name": "الثاني", "start_date": "2091-03-01", "end_date": "2091-02-01"})
    assert bad.status_code == 422
    bad2 = client.patch(f"{API}/semesters/{ok.json()['id']}", headers=admin, json={"end_date": "2090-01-01"})
    assert bad2.status_code == 422 and bad2.json()["detail"] == "invalid_value"
    # year with a semester cannot be deleted
    assert client.delete(f"{API}/academic-years/{y['id']}", headers=admin).status_code == 409


def test_writes_are_audited(client, admin, university_id):
    f = mk_faculty(client, admin, university_id)
    client.patch(f"{API}/faculties/{f['id']}", headers=admin, json={"name": "y"})
    with SessionLocal() as db:
        actions = [r[0] for r in db.execute(text(
            "SELECT action FROM audit_logs WHERE entity_type='faculty' AND entity_id=:i ORDER BY id"), {"i": f["id"]})]
    assert actions == ["faculty.create", "faculty.update"]
