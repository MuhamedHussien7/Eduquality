import uuid

import pytest
from sqlalchemy import select, text

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models import Courses, Departments, Faculties, Programs, Roles, Universities, UserRoles
from tests.helpers import auth, make_xlsx

API = "/api/v1"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
COMMENT = "T_TESTCOMMENT الشرح ممتاز"


@pytest.fixture()
def setup(client, world):
    """Two courses + four students enrolled in the first one (so enrolled_count = 4)."""
    t, h = world["tag"], world["h"]
    book = make_xlsx({
        "courses": [["course_code", "name", "department_code"], [t + "C1", "Networks", world["dept"]],
                    [t + "C2", "Cloud", world["dept"]]],
        "students": [["student_code", "full_name"]] + [[f"{t}S{i}", f"طالب {i} علي"] for i in range(4)],
        "enrollments": [["student_code", "course_code", "academic_year", "semester"]] +
                       [[f"{t}S{i}", t + "C1", world["year"], world["sem"]] for i in range(4)],
    })
    r = client.post(f"{API}/import/commit", headers=h, files={"file": ("f.xlsx", book, XLSX)})
    assert r.json()["committed"], r.text
    years = client.get(f"{API}/academic-years", headers=h).json()
    year = next(y for y in years if y["name"] == world["year"])
    sem = client.get(f"{API}/semesters?academic_year_id={year['id']}", headers=h).json()[0]
    return {**world, "semester_id": sem["id"], "t": t}



def add_cross_university_assignment(user_id):
    with SessionLocal() as db:
        university = Universities(
            name="T Cross-University",
            code="T_" + uuid.uuid4().hex[:8],
        )
        db.add(university)
        db.flush()
        role_id = db.scalar(select(Roles.id).where(
            Roles.code == "quality_officer", Roles.university_id.is_(None)
        ))
        db.add(UserRoles(user_id=user_id, role_id=role_id, university_id=university.id))
        db.commit()
        return university.id


def schedule_file(t):
    return make_xlsx({"الجدول": [
        ["كود المقرر", "اسم المقرر", "المحاضر", "اليوم", "من", "إلى", "القاعة"],
        [t + "C1", "", "د. أحمد", "الأحد", "10:00", "12:00", "A1"],       # matched by code
        [t + "C1", "", "د. أحمد", "الثلاثاء", "10:00", "11:00", "A1"],    # same course, another day
        ["", "Cloud", "د. سارة", "الاثنين", "09:00", "10:30", "B2"],      # exact name
        ["", "Clouds", "د. سارة", "الاثنين", "11:00", "12:00", "B2"],     # fuzzy name -> matched
        ["", "Cloud Comp", "د. سارة", "", "", "", ""],                     # fuzzy name -> ambiguous
        ["NOPE1", "Quantum Physics", "د. ما", "", "", "", ""],            # nothing -> unmatched
    ]})


def upload(client, s, data=None, **extra):
    r = client.post(f"{API}/schedules", headers=s["h"], data={"semester_id": s["semester_id"], **extra},
                    files={"file": ("schedule.xlsx", data or schedule_file(s["t"]), XLSX)})
    return r


def template_id(client, s):
    ts = client.get(f"{API}/survey-templates", headers=s["h"]).json()
    return next(t["id"] for t in ts if t["question_count"] == 20)


def generate(client, s, upload_id, **body):
    return client.post(f"{API}/schedules/{upload_id}/generate", headers=s["h"],
                       json={"template_id": template_id(client, s), **body})


def surveys_of(client, s):
    return [x for x in client.get(f"{API}/surveys?semester_id={s['semester_id']}", headers=s["h"]).json()
            if x["course_code"] and x["course_code"].startswith(s["t"])]


def answers_for(public, comment=True):
    out = []
    for sec in public["sections"]:
        for q in sec["questions"]:
            if q["options"]:
                out.append({"question_id": q["id"], "option_id": q["options"][1]["id"]})
            elif comment:
                out.append({"question_id": q["id"], "text": COMMENT})
    return out


def client_token():
    return "ct_" + uuid.uuid4().hex


# ------------------------------------------------------------------ schedule
def test_schedule_is_parsed_and_matched(client, setup):
    r = upload(client, setup)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["total"] == 6 and v["counts"] == {"matched": 4, "ambiguous": 1, "unmatched": 1}
    first = v["entries"][0]
    assert first["course"]["code"] == setup["t"] + "C1" and first["status"] == "matched"
    assert first["raw_instructor"] == "د. أحمد" and first["day_of_week"] == 6  # Sunday
    assert v["entries"][4]["status"] == "ambiguous" and v["entries"][4]["course"]["code"] == setup["t"] + "C2"
    assert v["entries"][5]["course"] is None
    with SessionLocal() as db:  # the schedule proves the courses are offered -> sections exist
        n = db.execute(text("SELECT count(*) FROM course_sections cs JOIN courses c ON c.id=cs.course_id "
                            "WHERE c.course_code LIKE 'T\\_%' AND cs.semester_id=:s"), {"s": setup["semester_id"]}).scalar_one()
    assert n == 2


def test_fix_unmatched_and_ambiguous_entries(client, setup):
    v = upload(client, setup).json()
    with SessionLocal() as db:
        c1 = db.execute(text("SELECT id FROM courses WHERE course_code=:c"), {"c": setup["t"] + "C1"}).scalar_one()
    for entry in (v["entries"][4], v["entries"][5]):
        r = client.patch(f"{API}/schedule-entries/{entry['id']}", headers=setup["h"], json={"course_id": c1})
        assert r.status_code == 200
    again = client.get(f"{API}/schedules/{v['id']}", headers=setup["h"]).json()
    assert again["counts"] == {"matched": 6, "ambiguous": 0, "unmatched": 0}
    assert again["entries"][5]["status"] == "manual"
    bad = client.patch(f"{API}/schedule-entries/{v['entries'][0]['id']}", headers=setup["h"], json={"course_id": 99999999})
    assert bad.status_code == 422 and bad.json()["detail"] == "invalid_course"


def test_schedule_upload_validation(client, setup):
    r = client.post(f"{API}/schedules", headers=setup["h"], data={"semester_id": setup["semester_id"]},
                    files={"file": ("s.csv", b"a", "text/csv")})
    assert r.status_code == 422 and r.json()["detail"] == "xlsx_only"
    assert upload(client, setup, data=b"not excel").json()["detail"] == "invalid_file"
    no_cols = make_xlsx({"x": [["foo", "bar"], [1, 2]]})
    assert upload(client, setup, data=no_cols).json()["detail"] == "no_course_column"
    r = client.post(f"{API}/schedules", headers=setup["h"], data={"semester_id": 99999999},
                    files={"file": ("s.xlsx", schedule_file(setup["t"]), XLSX)})
    assert r.status_code == 422 and r.json()["detail"] == "invalid_semester"


# ------------------------------------------------------------------ generation
def test_generate_one_survey_per_course_and_skip_duplicates(client, setup):
    v = upload(client, setup).json()
    g = generate(client, setup, v["id"]).json()
    assert g["created"] == 2 and g["skipped_existing"] == 0 and g["entries_not_ready"] == 2
    items = surveys_of(client, setup)
    assert len(items) == 2
    c1 = next(i for i in items if i["course_code"].endswith("C1"))
    assert "Networks" in c1["title"] and setup["year"] in c1["title"] and "الفصل الثاني" in c1["title"]
    assert c1["enrolled_count"] == 4 and c1["response_count"] == 0 and c1["effective_status"] == "open"
    again = generate(client, setup, v["id"]).json()
    assert again["created"] == 0 and again["skipped_existing"] == 2
    assert len(surveys_of(client, setup)) == 2
    with SessionLocal() as db:
        q, o = db.execute(text(
            "SELECT (SELECT count(*) FROM survey_questions WHERE survey_id=:i), "
            "(SELECT count(*) FROM survey_question_snapshot_options o JOIN survey_questions q ON q.id=o.question_id WHERE q.survey_id=:i)"),
            {"i": c1["id"]}).one()
    assert (q, o) == (20, 85)  # full snapshot of the template


def test_generate_with_future_open_date_is_scheduled(client, setup):
    v = upload(client, setup).json()
    generate(client, setup, v["id"], open_at="2099-01-01T08:00:00Z", close_at="2099-02-01T08:00:00Z")
    assert {i["effective_status"] for i in surveys_of(client, setup)} == {"scheduled"}
    bad = generate(client, setup, v["id"], open_at="2099-02-01T08:00:00Z", close_at="2099-01-01T08:00:00Z")
    assert bad.status_code == 422 and bad.json()["detail"] == "invalid_dates"


# ------------------------------------------------------------------ student side
def make_survey(client, setup):
    v = upload(client, setup).json()
    generate(client, setup, v["id"])
    return next(i for i in surveys_of(client, setup) if i["course_code"].endswith("C1"))


def test_public_page_and_anonymous_response_flow(client, setup):
    s = make_survey(client, setup)
    tok = s["public_token"]
    page = client.get(f"{API}/public/surveys/{tok}")  # no login needed
    assert page.status_code == 200
    pub = page.json()
    assert pub["status"] == "open" and len(pub["sections"]) == 6
    assert "كلية الحاسبات والذكاء الاصطناعي" in pub["description"] and "سرية تامة" in pub["description"]
    assert "**هذا الاستبيان**" in pub["description"] and pub["description"].count("\n\n") == 2
    assert sum(len(x["questions"]) for x in pub["sections"]) == 20
    body = {"client_token": client_token(), "answers": answers_for(pub)}
    assert client.post(f"{API}/public/surveys/{tok}/responses", json=body).status_code == 201
    dup = client.post(f"{API}/public/surveys/{tok}/responses", json=body)  # same browser again
    assert dup.status_code == 409 and dup.json()["detail"] == "already_submitted"
    other = {"client_token": client_token(), "answers": answers_for(pub)}
    assert client.post(f"{API}/public/surveys/{tok}/responses", json=other).status_code == 201

    item = next(i for i in surveys_of(client, setup) if i["id"] == s["id"])
    assert item["response_count"] == 2 and item["enrolled_count"] == 4 and item["response_rate"] == 50.0
    with SessionLocal() as db:
        anon = db.execute(text("SELECT count(*) FROM survey_responses WHERE survey_id=:i AND student_id IS NULL"),
                          {"i": s["id"]}).scalar_one()
        nums = db.execute(text("SELECT DISTINCT a.answer_numeric FROM survey_answers a JOIN survey_responses r ON r.id=a.response_id "
                               "WHERE r.survey_id=:i AND a.answer_numeric IS NOT NULL"), {"i": s["id"]}).scalars().all()
        fb = db.execute(text("SELECT count(*), bool_and(is_anonymous), bool_and(student_id IS NULL) FROM feedback "
                             "WHERE survey_id=:i AND comment LIKE '%T\\_TESTCOMMENT%'"), {"i": s["id"]}).one()
    assert anon == 2 and [float(n) for n in nums] == [4.0]   # option 2 of the scale = "أوافق" = 4
    assert fb[0] == 6 and fb[1] and fb[2]                    # 3 open questions x 2 responses feed the NLP later


def test_response_validation(client, setup):
    s = make_survey(client, setup)
    tok = s["public_token"]
    pub = client.get(f"{API}/public/surveys/{tok}").json()
    url = f"{API}/public/surveys/{tok}/responses"
    full = answers_for(pub)

    missing = {"client_token": client_token(), "answers": full[1:]}  # first required question unanswered
    assert client.post(url, json=missing).json()["detail"] == "missing_required"

    first_q = pub["sections"][0]["questions"][0]
    other_opt = pub["sections"][0]["questions"][1]["options"][0]["id"]  # option of a different question
    wrong = {"client_token": client_token(), "answers": [{"question_id": first_q["id"], "option_id": other_opt}] + full[1:]}
    assert client.post(url, json=wrong).json()["detail"] == "invalid_answer"

    dup_q = {"client_token": client_token(), "answers": full + [full[0]]}
    assert client.post(url, json=dup_q).json()["detail"] == "invalid_answer"

    long_text = [dict(a, text="x" * 2001) if "text" in a else a for a in full]
    assert client.post(url, json={"client_token": client_token(), "answers": long_text}).json()["detail"] == "text_too_long"

    assert client.post(url, json={"client_token": "short", "answers": full}).status_code == 422
    assert client.get(f"{API}/public/surveys/does-not-exist").status_code == 404
    assert surveys_of(client, setup)[0]["response_count"] == 0  # nothing leaked into the database


def test_open_and_close_controls(client, setup):
    s = make_survey(client, setup)
    tok, h = s["public_token"], setup["h"]
    pub = client.get(f"{API}/public/surveys/{tok}").json()
    body = {"client_token": client_token(), "answers": answers_for(pub)}

    client.patch(f"{API}/surveys/{s['id']}", headers=h, json={"status": "closed"})
    closed = client.get(f"{API}/public/surveys/{tok}").json()
    assert closed["status"] == "closed" and closed["sections"] == []   # questions are not exposed
    r = client.post(f"{API}/public/surveys/{tok}/responses", json=body)
    assert r.status_code == 403 and r.json()["detail"] == "not_open"

    client.patch(f"{API}/surveys/{s['id']}", headers=h, json={"status": "open"})
    assert client.post(f"{API}/public/surveys/{tok}/responses", json=body).status_code == 201

    past = client.patch(f"{API}/surveys/{s['id']}", headers=h, json={"close_at": "2000-01-01T00:00:00Z"})
    assert past.status_code in (200, 422)
    assert client.patch(f"{API}/surveys/{s['id']}", headers=h, json={"status": "weird"}).status_code == 422


def test_delete_only_without_responses(client, setup):
    s = make_survey(client, setup)
    pub = client.get(f"{API}/public/surveys/{s['public_token']}").json()
    client.post(f"{API}/public/surveys/{s['public_token']}/responses",
                json={"client_token": client_token(), "answers": answers_for(pub)})
    r = client.delete(f"{API}/surveys/{s['id']}", headers=setup["h"])
    assert r.status_code == 409 and r.json()["detail"] == "has_responses"
    empty = next(i for i in surveys_of(client, setup) if i["response_count"] == 0)
    assert client.delete(f"{API}/surveys/{empty['id']}", headers=setup["h"]).status_code == 204


# ------------------------------------------------------------------ permissions
def test_permissions(client, make_user, setup):
    student = auth(client, make_user("student"))
    f = ("s.xlsx", schedule_file(setup["t"]), XLSX)
    assert client.post(f"{API}/schedules", headers=student, data={"semester_id": 1}, files={"file": f}).status_code == 403
    assert client.get(f"{API}/surveys", headers=student).status_code == 403
    assert client.get(f"{API}/survey-templates", headers=student).status_code == 403
    assert client.get(f"{API}/surveys").status_code == 401
    officer = auth(client, make_user("quality_officer", faculty_id=_faculty_id(setup)))
    assert client.get(f"{API}/surveys", headers=officer).status_code == 200


def _faculty_id(setup):
    with SessionLocal() as db:
        return db.execute(text("SELECT id FROM faculties WHERE code=:c"), {"c": setup["tag"]}).scalar_one()



def test_survey_endpoints_reject_ambiguous_university_assignments(client, setup):
    user_id = decode_access_token(setup["h"]["Authorization"].split()[1])
    other_university_id = add_cross_university_assignment(user_id)
    try:
        for endpoint in ("/surveys", "/courses", "/survey-templates"):
            response = client.get(f"{API}{endpoint}", headers=setup["h"])
            assert response.status_code == 403
            assert response.json()["detail"] == "ambiguous_university"
    finally:
        with SessionLocal() as db:
            db.delete(db.get(Universities, other_university_id))
            db.commit()


def test_course_list_for_manual_matching(client, setup):
    items = client.get(f"{API}/courses", headers=setup["h"]).json()
    mine = [c["code"] for c in items if c["code"].startswith(setup["t"])]
    assert sorted(mine) == [setup["t"] + "C1", setup["t"] + "C2"]

 

def test_schedule_upload_and_manual_matching_respect_academic_scope(client, setup):
    other_code = "T_SCHED_" + uuid.uuid4().hex[:8]
    with SessionLocal() as db:
        other = Universities(name="جامعة جدول أخرى", code=other_code)
        db.add(other)
        db.flush()
        other_id = other.id
        faculty = Faculties(university_id=other_id, name="كلية أخرى", code=other_code + "F")
        db.add(faculty)
        db.flush()
        department = Departments(faculty_id=faculty.id, name="قسم آخر", code=other_code + "D")
        db.add(department)
        db.flush()
        foreign_program = Programs(department_id=department.id, name="برنامج آخر", code=other_code + "P")
        db.add(foreign_program)
        db.flush()
        foreign_department_id = department.id
        foreign_program_id = foreign_program.id
        db.commit()

    foreign_program_upload = upload(client, setup, program_id=foreign_program_id)
    assert foreign_program_upload.status_code == 422
    assert foreign_program_upload.json()["detail"] == "invalid_program"
    foreign_department_upload = upload(client, setup, department_id=foreign_department_id)
    assert foreign_department_upload.status_code == 422
    assert foreign_department_upload.json()["detail"] == "invalid_department"

    other_dept_code = "T_SCHED_LOCAL_" + uuid.uuid4().hex[:6]
    local_department = client.post(f"{API}/departments", headers=setup["h"], json={
        "faculty_id": setup["faculty_id"], "name": "قسم محلي آخر", "code": other_dept_code,
    })
    assert local_department.status_code == 201, local_department.text
    local_department_id = local_department.json()["id"]
    local_program = client.post(f"{API}/programs", headers=setup["h"], json={
        "department_id": local_department_id, "name": "برنامج محلي آخر", "code": other_dept_code + "P",
    })
    assert local_program.status_code == 201, local_program.text

    mismatch = upload(
        client, setup, program_id=setup["program_id"], department_id=local_department_id
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["detail"] == "academic_scope_mismatch"

    scoped_upload = upload(client, setup, program_id=setup["program_id"]).json()
    with SessionLocal() as db:
        outside_course = Courses(
            university_id=university_id_for_faculty(db, setup["faculty_id"]),
            department_id=local_department_id, course_code=other_dept_code + "C",
            name="مقرر خارج البرنامج",
        )
        db.add(outside_course)
        db.flush()
        outside_course_id = outside_course.id
    entry_id = scoped_upload["entries"][0]["id"]
    rejected = client.patch(
        f"{API}/schedule-entries/{entry_id}", headers=setup["h"],
        json={"course_id": outside_course_id},
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"] == "invalid_course"

    with SessionLocal() as db:
        db.delete(db.get(Universities, other_id))
        db.commit()


def university_id_for_faculty(db, faculty_id):
    return db.scalar(select(Faculties.university_id).where(Faculties.id == faculty_id))

 

def test_quality_officer_is_limited_to_assigned_faculty_for_schedule_generation(client, setup, make_user):
    university_id = university_id_for_faculty_id(setup["faculty_id"])
    suffix = "T_QSCOPE_" + uuid.uuid4().hex[:6]
    faculty = client.post(f"{API}/faculties", headers=setup["h"], json={
        "university_id": university_id, "name": "كلية خارج النطاق", "code": suffix + "F",
    })
    assert faculty.status_code == 201, faculty.text
    department = client.post(f"{API}/departments", headers=setup["h"], json={
        "faculty_id": faculty.json()["id"], "name": "قسم خارج النطاق", "code": suffix + "D",
    })
    assert department.status_code == 201, department.text
    program = client.post(f"{API}/programs", headers=setup["h"], json={
        "department_id": department.json()["id"], "name": "برنامج خارج النطاق", "code": suffix + "P",
    })
    assert program.status_code == 201, program.text
    with SessionLocal() as db:
        db.add(Courses(
            university_id=university_id, department_id=department.json()["id"],
            course_code=suffix + "C", name="مقرر خارج النطاق",
        ))
        db.commit()

    officer_email = make_user("quality_officer", faculty_id=setup["faculty_id"])
    officer = auth(client, officer_email)
    visible_courses = client.get(f"{API}/courses", headers=officer)
    assert visible_courses.status_code == 200
    assert all(item["code"] != suffix + "C" for item in visible_courses.json())

    no_scope = client.post(
        f"{API}/schedules", headers=officer, data={"semester_id": setup["semester_id"]},
        files={"file": ("schedule.xlsx", schedule_file(setup["t"]), XLSX)},
    )
    assert no_scope.status_code == 404
    foreign_program = client.post(
        f"{API}/schedules", headers=officer,
        data={"semester_id": setup["semester_id"], "program_id": program.json()["id"]},
        files={"file": ("schedule.xlsx", schedule_file(setup["t"]), XLSX)},
    )
    assert foreign_program.status_code == 404

    own_program = client.post(
        f"{API}/schedules", headers=officer,
        data={"semester_id": setup["semester_id"], "program_id": setup["program_id"]},
        files={"file": ("schedule.xlsx", schedule_file(setup["t"]), XLSX)},
    )
    assert own_program.status_code == 201, own_program.text


def university_id_for_faculty_id(faculty_id):
    with SessionLocal() as db:
        return db.scalar(select(Faculties.university_id).where(Faculties.id == faculty_id))
