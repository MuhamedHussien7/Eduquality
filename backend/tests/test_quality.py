import uuid
from decimal import Decimal

import pytest
from sqlalchemy import text, select, delete

from app.models import Faculties, Universities, Users
from app.services.users import create_user

from app.core.database import SessionLocal
from tests.helpers import auth

API = "/api/v1"


@pytest.fixture(autouse=True)
def cleanup_quality():
    yield
    with SessionLocal() as db:
        db.execute(text("DELETE FROM quality_frameworks WHERE name LIKE 'T_QUALITY_%'"))
        db.execute(text("DELETE FROM audit_logs WHERE entity_type LIKE 'quality_%'"))
        db.commit()


def code():
    return "T_" + uuid.uuid4().hex[:8]



def _kpi_xlsx(rows):
    from io import BytesIO
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "KPIs"
    sheet.append(["Criteria_Code", "Name", "Description", "Formula", "Unit", "Target_Value", "Measurement_Frequency"])
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_quality_officer_can_manage_framework_tree(client, make_user, university_id, world):
    headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{suffix}", "version": "1.0"
    })
    assert framework.status_code == 201, framework.text
    framework_id = framework.json()["id"]

    standard = client.post(f"{API}/quality/standards", headers=headers, json={
        "framework_id": framework_id, "code": suffix, "name": "معيار تجريبي"
    })
    assert standard.status_code == 201, standard.text
    standard_id = standard.json()["id"]

    criterion = client.post(f"{API}/quality/criteria", headers=headers, json={
        "standard_id": standard_id, "code": suffix, "name": "عنصر تجريبي", "weight": 25
    })
    assert criterion.status_code == 201, criterion.text
    criterion_id = criterion.json()["id"]

    kpi = client.post(f"{API}/quality/kpis", headers=headers, json={
        "criteria_id": criterion_id, "name": "مؤشر تجريبي", "target_value": 80, "unit": "%"
    })
    assert kpi.status_code == 201, kpi.text
    assert Decimal(kpi.json()["target_value"]) == Decimal("80.00")

    assert client.get(f"{API}/quality/standards?framework_id={framework_id}", headers=headers).json()[0]["id"] == standard_id
    assert client.delete(f"{API}/quality/criteria/{criterion_id}", headers=headers).status_code == 409


def test_quality_write_requires_framework_permission(client, make_user, university_id):
    student_headers = auth(client, make_user("student"))
    assert client.get(f"{API}/quality/frameworks", headers=student_headers).status_code == 200
    response = client.post(f"{API}/quality/frameworks", headers=student_headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{code()}"
    })
    assert response.status_code == 403


def _criteria_xlsx(rows):
    from io import BytesIO
    from openpyxl import Workbook
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Code", "Name", "Description", "Weight"])
    for row in rows:
        sheet.append(row)
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def test_criteria_bulk_import_preview_then_commit(client, make_user, university_id, world):
    headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{suffix}"
    }).json()
    standard = client.post(f"{API}/quality/standards", headers=headers, json={
        "framework_id": framework["id"], "code": suffix, "name": "معيار استيراد"
    }).json()
    payload = _criteria_xlsx([[f"{suffix}-01", "عنصر أول", "وصف", None],
                              [f"{suffix}-02", "عنصر ثان", None, 25]])

    preview = client.post(f"{API}/quality/criteria/import-preview", headers=headers,
                          data={"standard_id": str(standard["id"])},
                          files={"file": ("criteria.xlsx", payload,
                                 "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert preview.status_code == 200, preview.text
    assert preview.json()["can_commit"] is True
    assert preview.json()["total"] == 2
    assert preview.json()["rows"][0]["weight"] is None

    committed = client.post(f"{API}/quality/criteria/import-commit", headers=headers,
                            data={"standard_id": str(standard["id"])},
                            files={"file": ("criteria.xlsx", payload,
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert committed.status_code == 200, committed.text
    assert committed.json()["created"] == 2

    duplicate = client.post(f"{API}/quality/criteria/import-preview", headers=headers,
                            data={"standard_id": str(standard["id"])},
                            files={"file": ("criteria.xlsx", payload,
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert duplicate.json()["can_commit"] is False
    assert duplicate.json()["errors"]



def test_kpi_bulk_import_preview_then_commit(client, make_user, university_id, world):
    headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{suffix}"
    }).json()
    standard = client.post(f"{API}/quality/standards", headers=headers, json={
        "framework_id": framework["id"], "code": suffix, "name": "معيار مؤشرات تجريبي"
    }).json()
    criterion = client.post(f"{API}/quality/criteria", headers=headers, json={
        "standard_id": standard["id"], "code": f"{suffix}-C1", "name": "عنصر تجريبي"
    }).json()

    payload = _kpi_xlsx([
        [criterion["code"], "مؤشر أول", "وصف", "عدد الحالات / الإجمالي", "%", 80, "سنوي"],
        [criterion["code"], "مؤشر ثان", None, None, "عدد", None, "فصلي"],
    ])
    upload = {"file": ("kpis.xlsx", payload, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")}

    preview = client.post(f"{API}/quality/kpis/import-preview", headers=headers,
                          data={"standard_id": str(standard["id"])}, files=upload)
    assert preview.status_code == 200, preview.text
    assert preview.json()["can_commit"] is True
    assert preview.json()["total"] == 2
    assert preview.json()["rows"][0]["criteria_id"] == criterion["id"]
    assert preview.json()["rows"][0]["target_value"] == "80"
    assert client.get(f"{API}/quality/kpis?criteria_id={criterion['id']}", headers=headers).json() == []

    committed = client.post(f"{API}/quality/kpis/import-commit", headers=headers,
                            data={"standard_id": str(standard["id"])}, files=upload)
    assert committed.status_code == 200, committed.text
    assert committed.json()["committed"] is True
    assert committed.json()["created"] == 2
    saved = client.get(f"{API}/quality/kpis?criteria_id={criterion['id']}", headers=headers)
    assert saved.status_code == 200
    assert len(saved.json()) == 2
    assert {item["name"] for item in saved.json()} == {"مؤشر أول", "مؤشر ثان"}


def test_kpi_bulk_import_rejects_unknown_criterion_and_duplicates(client, make_user, university_id, world):
    headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{suffix}"
    }).json()
    standard = client.post(f"{API}/quality/standards", headers=headers, json={
        "framework_id": framework["id"], "code": suffix, "name": "معيار تحقق"
    }).json()
    criterion = client.post(f"{API}/quality/criteria", headers=headers, json={
        "standard_id": standard["id"], "code": f"{suffix}-C1", "name": "عنصر تجريبي"
    }).json()

    payload = _kpi_xlsx([
        [criterion["code"], "مؤشر مكرر", None, None, None, None, None],
        [criterion["code"], "مؤشر مكرر", None, None, None, None, None],
        ["UNKNOWN-CODE", "مؤشر آخر", None, None, None, None, None],
    ])
    response = client.post(f"{API}/quality/kpis/import-preview", headers=headers,
                            data={"standard_id": str(standard["id"])},
                            files={"file": ("kpis.xlsx", payload,
                                   "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert response.status_code == 200, response.text
    assert response.json()["can_commit"] is False
    assert len(response.json()["errors"]) == 2
    assert client.get(f"{API}/quality/kpis?criteria_id={criterion['id']}", headers=headers).json() == []


def test_kpi_bulk_import_validates_numeric_target_precision(client, make_user, university_id, world):
    headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=headers, json={
        "university_id": university_id, "name": f"T_QUALITY_{suffix}"
    }).json()
    standard = client.post(f"{API}/quality/standards", headers=headers, json={
        "framework_id": framework["id"], "code": suffix, "name": "معيار حدود المستهدف"
    }).json()
    criterion = client.post(f"{API}/quality/criteria", headers=headers, json={
        "standard_id": standard["id"], "code": f"{suffix}-C1", "name": "عنصر تجريبي"
    }).json()

    payload = _kpi_xlsx([
        [criterion["code"], "مستهدف عند الحد الأقصى", None, None, "درجة", 9999999999.99, "سنوي"],
        [criterion["code"], "مستهدف يتجاوز الحد الأقصى", None, None, "درجة", 10000000000, "سنوي"],
    ])
    response = client.post(f"{API}/quality/kpis/import-preview", headers=headers,
                           data={"standard_id": str(standard["id"])},
                           files={"file": ("kpis.xlsx", payload,
                                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["can_commit"] is False
    assert result["total"] == 2
    assert result["valid"] == 1
    assert len(result["errors"]) == 1
    assert "القيمة المستهدفة" in result["errors"][0]["errors"][0]
    assert result["rows"][0]["target_value"] == "9999999999.99"
    assert client.get(f"{API}/quality/kpis?criteria_id={criterion['id']}", headers=headers).json() == []



def test_quality_framework_tree_is_isolated_between_universities(
    client, make_user, world, university_id
):
    own_headers = auth(client, make_user("quality_officer", faculty_id=world["faculty_id"]))
    other_code = "T_QUNI_" + uuid.uuid4().hex[:8]
    other_email = f"quality_other_{uuid.uuid4().hex[:8]}@eduquality-test.com"
    with SessionLocal() as db:
        other = Universities(name="جامعة جودة أخرى", code=other_code)
        db.add(other)
        db.flush()
        other_id = other.id
        faculty = Faculties(university_id=other_id, name="كلية أخرى", code=other_code + "F")
        db.add(faculty)
        db.flush()
        create_user(
            db, email=other_email, password="SecureTestPassword123",
            first_name="Quality", last_name="Officer", role_code="quality_officer",
            university_id=other_id, faculty_id=faculty.id,
        )

    other_headers = auth(client, other_email)
    suffix = code()
    framework = client.post(f"{API}/quality/frameworks", headers=other_headers, json={
        "university_id": other_id, "name": f"T_QUALITY_{suffix}",
    })
    assert framework.status_code == 201, framework.text
    framework_id = framework.json()["id"]
    standard = client.post(f"{API}/quality/standards", headers=other_headers, json={
        "framework_id": framework_id, "code": suffix, "name": "معيار جامعة أخرى",
    })
    assert standard.status_code == 201, standard.text
    standard_id = standard.json()["id"]
    criterion = client.post(f"{API}/quality/criteria", headers=other_headers, json={
        "standard_id": standard_id, "code": suffix + "C", "name": "عنصر جامعة أخرى",
    })
    assert criterion.status_code == 201, criterion.text
    criterion_id = criterion.json()["id"]
    kpi = client.post(f"{API}/quality/kpis", headers=other_headers, json={
        "criteria_id": criterion_id, "name": "مؤشر جامعة أخرى",
    })
    assert kpi.status_code == 201, kpi.text
    kpi_id = kpi.json()["id"]

    visible = client.get(f"{API}/quality/frameworks", headers=own_headers)
    assert visible.status_code == 200
    assert framework_id not in {row["id"] for row in visible.json()}
    assert client.get(f"{API}/quality/standards?framework_id={framework_id}", headers=own_headers).json() == []
    assert client.get(f"{API}/quality/criteria?standard_id={standard_id}", headers=own_headers).json() == []
    assert client.get(f"{API}/quality/kpis?criteria_id={criterion_id}", headers=own_headers).json() == []

    assert client.post(f"{API}/quality/frameworks", headers=own_headers, json={
        "university_id": other_id, "name": f"T_QUALITY_{suffix}_BLOCKED",
    }).status_code == 404
    assert client.post(f"{API}/quality/standards", headers=own_headers, json={
        "framework_id": framework_id, "code": suffix + "X", "name": "ممنوع",
    }).status_code == 404
    assert client.post(f"{API}/quality/criteria", headers=own_headers, json={
        "standard_id": standard_id, "code": suffix + "X", "name": "ممنوع",
    }).status_code == 404
    assert client.post(f"{API}/quality/kpis", headers=own_headers, json={
        "criteria_id": criterion_id, "name": "ممنوع",
    }).status_code == 404

    assert client.patch(f"{API}/quality/frameworks/{framework_id}", headers=own_headers, json={"name": "ممنوع"}).status_code == 404
    assert client.patch(f"{API}/quality/standards/{standard_id}", headers=own_headers, json={"name": "ممنوع"}).status_code == 404
    assert client.patch(f"{API}/quality/criteria/{criterion_id}", headers=own_headers, json={"name": "ممنوع"}).status_code == 404
    assert client.patch(f"{API}/quality/kpis/{kpi_id}", headers=own_headers, json={"name": "ممنوع"}).status_code == 404
    assert client.delete(f"{API}/quality/frameworks/{framework_id}", headers=own_headers).status_code == 404
    assert client.delete(f"{API}/quality/standards/{standard_id}", headers=own_headers).status_code == 404
    assert client.delete(f"{API}/quality/criteria/{criterion_id}", headers=own_headers).status_code == 404
    assert client.delete(f"{API}/quality/kpis/{kpi_id}", headers=own_headers).status_code == 404

    payload = _criteria_xlsx([[suffix + "IMP", "عنصر ممنوع", None, None]])
    imported = client.post(
        f"{API}/quality/criteria/import-preview", headers=own_headers,
        data={"standard_id": str(standard_id)},
        files={"file": ("criteria.xlsx", payload,
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert imported.status_code == 404

    with SessionLocal() as db:
        db.execute(delete(Users).where(Users.email == other_email))
        db.execute(delete(Universities).where(Universities.id == other_id))
        db.commit()
