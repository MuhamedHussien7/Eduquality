import uuid
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook
from sqlalchemy import text

from app.core.database import SessionLocal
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
