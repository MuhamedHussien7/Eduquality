import uuid
from io import BytesIO
from types import SimpleNamespace

from fastapi import HTTPException

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import select, text

from app.api.v1.imports import _university_id
from app.core.database import SessionLocal
from app.models import Faculties
from tests.helpers import auth, make_xlsx

API = "/api/v1/import"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def good_file(w, n_students=2):
    t = w["tag"]
    return make_xlsx({
        "المواد": [["كود المقرر", "اسم المقرر", "الساعات المعتمدة", "كود القسم"],
                   [t + "C1", "Networks", 3, w["dept"]], [t + "C2", "Cloud", 3, w["dept"]]],
        "الطلاب": [["كود الطالب", "الاسم الكامل", "كود البرنامج", "المستوى"]] +
                  [[f"{t}S{i}", f"طالب رقم {i} علي", w["prog"], 4] for i in range(n_students)],
        "التسجيلات": [["كود الطالب", "كود المقرر", "العام الدراسي", "الفصل الدراسي"]] +
                     [[f"{t}S{i}", t + "C1", w["year"], w["sem"]] for i in range(n_students)],
    })


def post(client, w, path, data):
    return client.post(f"{API}/{path}", headers=w["h"], files={"file": ("f.xlsx", data, XLSX)})


def counts():
    with SessionLocal() as db:
        return [db.execute(text(q)).scalar_one() for q in (
            "SELECT count(*) FROM courses WHERE course_code LIKE 'T\\_%'",
            "SELECT count(*) FROM students WHERE student_code LIKE 'T\\_%'",
            "SELECT count(*) FROM enrollments e JOIN students s ON s.id=e.student_id WHERE s.student_code LIKE 'T\\_%'")]


def sheet(report, key):
    return next(s for s in report["sheets"] if s["sheet"] == key)


def test_preview_reports_but_saves_nothing(client, world):
    r = post(client, world, "preview", good_file(world))
    assert r.status_code == 200
    rep = r.json()
    assert rep["ok"] and not rep["committed"]
    assert sheet(rep, "courses")["created"] == 2
    assert sheet(rep, "students")["created"] == 2
    enr = sheet(rep, "enrollments")
    assert enr["created"] == 2 and any("شعبة" in n for n in enr["notes"])  # section auto-created
    assert counts() == [0, 0, 0]


def test_commit_saves_then_reimport_is_idempotent(client, world):
    rep = post(client, world, "commit", good_file(world)).json()
    assert rep["committed"] and counts() == [2, 2, 2]
    again = post(client, world, "commit", good_file(world)).json()
    assert again["committed"] and counts() == [2, 2, 2]  # nothing duplicated
    assert sheet(again, "courses")["created"] == 0 and sheet(again, "courses")["unchanged"] == 2
    assert sheet(again, "students")["unchanged"] == 2
    with SessionLocal() as db:
        row = db.execute(text("SELECT u.is_active, u.email, s.current_level, u.first_name, u.last_name "
                              "FROM students s JOIN users u ON u.id=s.user_id WHERE s.student_code LIKE 'T\\_%S0'")).one()
    assert row.is_active is False and row.email.endswith("@students.invalid") and row.current_level == 4
    assert row.first_name == "طالب" and row.last_name == "رقم 0 علي"


def test_update_existing_values(client, world):
    post(client, world, "commit", good_file(world))
    t = world["tag"]
    changed = make_xlsx({"المواد": [["course code", "name", "credits"], [t + "C1", "Computer Networks 2", 4]]})
    rep = post(client, world, "commit", changed).json()
    assert rep["committed"] and sheet(rep, "courses")["updated"] == 1
    with SessionLocal() as db:
        name, credits = db.execute(text("SELECT name, credit_hours FROM courses WHERE course_code=:c"), {"c": t + "C1"}).one()
    assert (name, credits) == ("Computer Networks 2", 4)  # English headers + aliases work


def test_errors_block_commit_and_name_the_row(client, world):
    t = world["tag"]
    bad = make_xlsx({
        "المواد": [["كود المقرر", "اسم المقرر", "الساعات المعتمدة", "كود القسم"],
                   [t + "C1", "Networks", "abc", world["dept"]],       # row 2: bad number
                   [t + "C2", "Cloud", 3, "NOPE"],                      # row 3: unknown department
                   [t + "C3", "OK course", 3, world["dept"]],           # row 4: fine
                   [t + "C3", "Duplicate", 3, world["dept"]]],          # row 5: duplicate in file
        "التسجيلات": [["كود الطالب", "كود المقرر", "العام الدراسي", "الفصل الدراسي"],
                      ["GHOST", t + "C3", world["year"], world["sem"]]],  # unknown student
    })
    rep = post(client, world, "commit", bad).json()
    assert not rep["ok"] and not rep["committed"]
    rows = {e["row"]: e["message"] for e in sheet(rep, "courses")["errors"]}
    assert set(rows) == {2, 3, 5}
    assert "رقمًا" in rows[2] and "NOPE" in rows[3] and "مكرر" in rows[5]
    assert sheet(rep, "enrollments")["error_count"] == 1
    assert counts() == [0, 0, 0]  # all-or-nothing


def test_missing_required_columns(client, world):
    rep = post(client, world, "preview", make_xlsx({"المواد": [["الاسم فقط"], ["x"]]})).json()
    err = sheet(rep, "courses")["errors"][0]["message"]
    assert not rep["ok"] and "كود المقرر" in err


def test_rejects_non_excel_and_garbage(client, world):
    r = client.post(f"{API}/preview", headers=world["h"], files={"file": ("f.csv", b"a,b", "text/csv")})
    assert r.status_code == 422 and r.json()["detail"] == "xlsx_only"
    r = post(client, world, "preview", b"this is not an excel file")
    assert r.status_code == 422 and r.json()["detail"] == "invalid_file"


def test_student_user_is_forbidden(client, make_user):
    h = auth(client, make_user("student"))
    assert client.get(f"{API}/template", headers=h).status_code == 403
    assert client.post(f"{API}/preview", headers=h, files={"file": ("f.xlsx", b"x", XLSX)}).status_code == 403


def test_template_contains_real_codes_and_is_importable(client, world):
    r = client.get(f"{API}/template", headers=world["h"])
    assert r.status_code == 200 and r.headers["content-type"] == XLSX
    wb = load_workbook(BytesIO(r.content))
    assert wb.sheetnames == ["تعليمات", "المواد", "الطلاب", "الشعب", "التسجيلات", "الأكواد"]
    codes = {row[1].value for row in wb["الأكواد"].iter_rows(min_row=2)}
    assert world["tag"] in codes and world["dept"] in codes and world["prog"] in codes
    # the untouched template parses (its sample codes don't exist, so it reports errors but does not crash)
    rep = post(client, world, "preview", r.content).json()
    assert rep["found_any"] and not rep["committed"]


def test_import_rejects_ambiguous_university_assignments(monkeypatch):
    from app.api.v1 import imports as import_routes

    monkeypatch.setattr(import_routes, "get_user_roles", lambda db, user_id: [
        {"university_id": 11}, {"university_id": 22},
    ])
    with pytest.raises(HTTPException) as exc:
        _university_id(None, SimpleNamespace(id=7))
    assert exc.value.status_code == 403
    assert exc.value.detail == "ambiguous_university"


def test_import_accepts_multiple_roles_in_same_university(monkeypatch):
    from app.api.v1 import imports as import_routes

    monkeypatch.setattr(import_routes, "get_user_roles", lambda db, user_id: [
        {"university_id": 11}, {"university_id": 11},
    ])
    assert _university_id(None, SimpleNamespace(id=7)) == 11


def test_section_delivery_mode_validation_and_existing_section_update(client, world):
    # The enrollment import creates the default section first.
    assert post(client, world, "commit", good_file(world)).json()["committed"]
    t = world["tag"]
    section_file = make_xlsx({"الشعب": [
        ["كود المقرر", "العام الدراسي", "الفصل الدراسي", "كود الشعبة", "السعة", "نمط الدراسة"],
        [t + "C1", world["year"], world["sem"], "1", 30, "ONLINE"],
    ]})
    rep = post(client, world, "commit", section_file).json()
    assert rep["committed"] and sheet(rep, "sections")["updated"] == 1

    with SessionLocal() as db:
        capacity, mode = db.execute(text(
            "SELECT cs.capacity, cs.delivery_mode FROM course_sections cs "
            "JOIN courses c ON c.id=cs.course_id WHERE c.course_code=:code AND cs.section_code='1'"
        ), {"code": t + "C1"}).one()
    assert (capacity, mode) == (30, "online")

    changed = make_xlsx({"الشعب": [
        ["كود المقرر", "العام الدراسي", "الفصل الدراسي", "كود الشعبة", "السعة", "نمط الدراسة"],
        [t + "C1", world["year"], world["sem"], "1", 40, "hybrid"],
    ]})
    updated = post(client, world, "commit", changed).json()
    assert updated["committed"] and sheet(updated, "sections")["updated"] == 1
    with SessionLocal() as db:
        capacity, mode = db.execute(text(
            "SELECT cs.capacity, cs.delivery_mode FROM course_sections cs "
            "JOIN courses c ON c.id=cs.course_id WHERE c.course_code=:code AND cs.section_code='1'"
        ), {"code": t + "C1"}).one()
    assert (capacity, mode) == (40, "hybrid")


def test_section_rejects_unknown_delivery_mode_and_rolls_back(client, world):
    t = world["tag"]
    data = make_xlsx({
        "المواد": [["كود المقرر", "اسم المقرر"], [t + "C1", "Networks"]],
        "الشعب": [
            ["كود المقرر", "العام الدراسي", "الفصل الدراسي", "كود الشعبة", "نمط الدراسة"],
            [t + "C1", world["year"], world["sem"], "1", "remote"],
        ],
    })
    rep = post(client, world, "commit", data).json()
    errors = sheet(rep, "sections")["errors"]
    assert not rep["ok"] and not rep["committed"]
    assert errors and "نمط الدراسة" in errors[0]["message"]
    assert counts() == [0, 0, 0]

 

def test_quality_officer_import_and_template_are_limited_to_assigned_faculty(client, world, make_user):
    suffix = world["tag"] + "OTHER"
    faculty = client.post("/api/v1/faculties", headers=world["h"], json={
        "university_id": university_id_for_faculty(world["faculty_id"]),
        "name": "كلية خارج النطاق", "code": suffix + "F",
    })
    assert faculty.status_code == 201, faculty.text
    department = client.post("/api/v1/departments", headers=world["h"], json={
        "faculty_id": faculty.json()["id"], "name": "قسم خارج النطاق", "code": suffix + "D",
    })
    assert department.status_code == 201, department.text
    program = client.post("/api/v1/programs", headers=world["h"], json={
        "department_id": department.json()["id"], "name": "برنامج خارج النطاق", "code": suffix + "P",
    })
    assert program.status_code == 201, program.text

    officer_email = make_user("quality_officer", faculty_id=world["faculty_id"])
    officer = auth(client, officer_email)
    template = client.get(f"{API}/template", headers=officer)
    assert template.status_code == 200
    workbook = load_workbook(BytesIO(template.content), data_only=True)
    reference_codes = {row[1] for row in workbook["الأكواد"].iter_rows(min_row=2, values_only=True) if row[1]}
    assert world["tag"] in reference_codes
    assert world["tag"] + "D" in reference_codes
    assert world["tag"] + "P" in reference_codes
    assert suffix + "F" not in reference_codes
    assert suffix + "D" not in reference_codes
    assert suffix + "P" not in reference_codes

    allowed = client.post(
        f"{API}/preview", headers=officer,
        files={"file": ("allowed.xlsx", good_file(world), XLSX)},
    )
    assert allowed.status_code == 200
    assert allowed.json()["ok"] is True

    foreign_file = make_xlsx({
        "المواد": [["كود المقرر", "اسم المقرر", "كود القسم"],
                   [suffix + "C", "مقرر خارج النطاق", suffix + "D"]],
    })
    rejected = client.post(
        f"{API}/preview", headers=officer,
        files={"file": ("foreign.xlsx", foreign_file, XLSX)},
    )
    assert rejected.status_code == 200
    assert rejected.json()["ok"] is False
    assert sheet(rejected.json(), "courses")["error_count"] == 1


def university_id_for_faculty(faculty_id):
    with SessionLocal() as db:
        return db.scalar(select(Faculties.university_id).where(Faculties.id == faculty_id))
