from io import BytesIO
import uuid

import pytest
from docx import Document
from sqlalchemy import select, text

from app.core.database import SessionLocal
from app.core.security import decode_access_token
from app.models import Courses, Departments, Faculties, FacultyMembers, InstructorAssignments, Programs, Surveys, Universities
from tests.helpers import auth, make_xlsx
from tests.test_surveys import (API, _faculty_id, add_cross_university_assignment, client_token, generate, make_survey, setup, surveys_of, upload)  # noqa: F401

COMMENTS = [  # one dict per response: (liked, disliked, suggestion)
    {"liked": "الشرح ممتاز والدكتور متعاون جدا T_TESTCOMMENT", "disliked": "عدم اتاحة كل المحاضرات اونلاين", "suggestion": "توفير برامج من الكلية"},
    {"liked": "التطبيق العملي مفيد", "disliked": "لا يوجد", "suggestion": "لا شئ"},
    {"disliked": "لا شئ", "suggestion": "تسهيل الامتحانات"},
    {},
]
OPTION_INDEX = [0, 0, 1, 2]   # أوافق بشدة, أوافق بشدة, أوافق, صحيح إلى حد ما  -> 5, 5, 4, 3


def kind_of(question_text):
    return "disliked" if "لم يعجبك" in question_text else "suggestion" if "اقتراح" in question_text else "liked"


def respond(client, token, idx, comments):
    pub = client.get(f"{API}/public/surveys/{token}").json()
    answers = []
    for sec in pub["sections"]:
        for q in sec["questions"]:
            if q["options"]:
                answers.append({"question_id": q["id"], "option_id": q["options"][idx]["id"]})
            elif comments.get(kind_of(q["text"])):
                answers.append({"question_id": q["id"], "text": comments[kind_of(q["text"])]})
    r = client.post(f"{API}/public/surveys/{token}/responses", json={"client_token": client_token(), "answers": answers})
    assert r.status_code == 201, r.text


@pytest.fixture()
def filled(client, setup):
    s = make_survey(client, setup)
    for idx, c in zip(OPTION_INDEX, COMMENTS):
        respond(client, s["public_token"], idx, c)
    return {**setup, "survey": s}


def get_results(client, f):
    return client.get(f"{API}/surveys/{f['survey']['id']}/results", headers=f["h"]).json()


def test_statistics_match_hand_calculation(client, filled):
    r = get_results(client, filled)
    assert r["responses"] == 4 and r["enrolled"] == 4 and r["response_rate"] == 100.0
    q = r["sections"][0]["questions"][0]
    assert [o["count"] for o in q["options"]] == [2, 1, 1, 0, 0]
    assert [o["pct"] for o in q["options"]] == [50, 25, 25, 0, 0]
    assert q["mean"] == 4.25 and q["satisfaction"] == 85.0 and q["band"] == "excellent"
    assert q["std_dev"] == pytest.approx(0.957, abs=0.001)
    assert (q["positive_pct"], q["neutral_pct"], q["negative_pct"]) == (75, 25, 0)
    assert [len(s["questions"]) for s in r["sections"]] == [4, 4, 4, 4, 1]
    assert r["sections"][0]["average"] == 85.0 and r["overall"] == 85.0 and r["overall_band"] == "excellent"
    assert r["course_name"] == "Networks" and r["course_code"].endswith("C1")
    assert r["instructors"] == ["د. أحمد"]            # taken from the uploaded schedule
    assert "85" in r["executive_summary"] and "100.0%" in r["executive_summary"]


def test_rating_bands_use_the_template_thresholds(client, setup):
    s = make_survey(client, setup)
    for idx in (2, 3):   # 3 and 2 -> mean 2.5 -> 50%
        respond(client, s["public_token"], idx, {})
    r = client.get(f"{API}/surveys/{s['id']}/results", headers=setup["h"]).json()
    assert r["overall"] == 50.0 and r["overall_band"] == "low"
    assert r["sections"][0]["questions"][0]["negative_pct"] == 50
    with SessionLocal() as db:   # 70..80 is 'satisfied'
        assert db.execute(text("SELECT satisfaction_thresholds FROM survey_templates WHERE id = "
                               "(SELECT template_id FROM surveys WHERE id=:i)"), {"i": s["id"]}).scalar_one() == {"low_below": 70, "excellent_from": 80}


def test_open_questions_themes_and_sentiment(client, filled):
    qs = {q["kind"]: q for q in get_results(client, filled)["open_questions"]}
    liked, disliked, sug = qs["liked"], qs["disliked"], qs["suggestion"]
    assert (liked["count"], liked["none_count"]) == (2, 0)
    assert {c["sentiment"] for c in liked["comments"]} == {"positive"}
    assert {"الشرح وأسلوب التدريس", "الجانب العملي والتطبيق"} <= {t["label"] for t in liked["themes"]}
    assert (disliked["count"], disliked["none_count"]) == (3, 2)           # "لا يوجد" and "لا شئ" are not complaints
    assert [c["text"] for c in disliked["comments"]] == ["عدم اتاحة كل المحاضرات اونلاين"]
    assert disliked["comments"][0]["sentiment"] == "negative"
    assert disliked["themes"][0]["label"] == "المحاضرات المسجلة والأونلاين"
    assert (sug["count"], sug["none_count"]) == (3, 1)
    assert {t["label"] for t in sug["themes"]} == {"البرامج والأدوات", "الامتحانات والتقييم"}
    assert all("answer_id" not in c and "feedback_id" not in c for q in qs.values() for c in q["comments"])


def test_empty_survey(client, setup):
    s = make_survey(client, setup)
    r = client.get(f"{API}/surveys/{s['id']}/results", headers=setup["h"]).json()
    assert r["responses"] == 0 and r["overall"] is None and r["response_rate"] == 0.0
    assert "لا توجد استجابات" in r["executive_summary"]
    assert client.post(f"{API}/surveys/{s['id']}/report", headers=setup["h"]).status_code == 200  # still builds


def test_saving_a_run_stores_stats_and_comment_results(client, filled):
    sid, h = filled["survey"]["id"], filled["h"]
    r = client.post(f"{API}/surveys/{sid}/analysis", headers=h)
    assert r.status_code == 200 and r.json()["run_id"] and r.json()["overall"] == 85.0
    client.post(f"{API}/surveys/{sid}/analysis", headers=h)   # second run replaces comment results, adds a run
    with SessionLocal() as db:
        runs = db.execute(text("SELECT count(*) FROM survey_analysis_runs WHERE survey_id=:i"), {"i": sid}).scalar_one()
        stats = db.execute(text("SELECT count(*), min(satisfaction_pct), bool_and(meets_target), min(rating_band) FROM survey_question_stats "
                                "WHERE analysis_run_id=(SELECT max(id) FROM survey_analysis_runs WHERE survey_id=:i)"), {"i": sid}).one()
        dist = db.execute(text("SELECT distribution FROM survey_question_stats WHERE analysis_run_id=(SELECT max(id) FROM survey_analysis_runs "
                               "WHERE survey_id=:i) LIMIT 1"), {"i": sid}).scalar_one()
        comments = db.execute(text("SELECT count(*) FROM feedback WHERE survey_id=:i"), {"i": sid}).scalar_one()
        sent = db.execute(text("SELECT count(*) FROM sentiment_results sr JOIN feedback f ON f.id=sr.feedback_id WHERE f.survey_id=:i"), {"i": sid}).scalar_one()
        topics = db.execute(text("SELECT count(*) FROM topic_results t JOIN feedback f ON f.id=t.feedback_id WHERE f.survey_id=:i"), {"i": sid}).scalar_one()
        model = db.execute(text("SELECT model_name FROM model_versions WHERE id=(SELECT model_version_id FROM survey_analysis_runs WHERE survey_id=:i LIMIT 1)"), {"i": sid}).scalar_one()
    assert runs == 2 and tuple(stats) == (17, 85, True, "excellent")
    assert dist["أوافق بشدة"] == 2
    assert comments == 8 and sent == 8 and topics >= 5     # every comment has exactly one sentiment, even after re-running
    assert model == "arabic-rule-based"


def test_word_report(client, filled):
    r = client.post(f"{API}/surveys/{filled['survey']['id']}/report", headers=filled["h"])
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    assert "attachment" in r.headers["content-disposition"] and r.headers["x-report-id"]
    doc = Document(BytesIO(r.content))
    body = "\n".join(p.text for p in doc.paragraphs)
    cells = [c.text for t in doc.tables for row in t.rows for c in row.cells]
    assert "تحليل استبانة مقرر دراسي" in body and "الجزء الأول" in body and "الجزء الثاني" in body
    assert "Networks" in "".join(cells) and "د. أحمد" in cells and "85" in cells
    assert [str(i) + "." for i in range(1, 18)] == [c for c in cells if c.endswith(".") and c[:-1].isdigit()][:17]
    assert "عدم اتاحة كل المحاضرات اونلاين" in body and "100.0%" not in body
    assert "مسؤول لجنة الاستبيانات" in "".join(cells)
    with SessionLocal() as db:
        row = db.execute(text("SELECT report_kind, output_format, status, survey_analysis_run_id IS NOT NULL, content->>'overall' "
                              "FROM generated_reports WHERE id=:i"), {"i": int(r.headers["x-report-id"])}).one()
    assert tuple(row) == ("survey_analysis", "docx", "draft", True, "85.0")



def test_results_endpoints_reject_ambiguous_university_assignments(client, setup):
    survey = make_survey(client, setup)
    user_id = decode_access_token(setup["h"]["Authorization"].split()[1])
    other_university_id = add_cross_university_assignment(user_id)
    try:
        sid = survey["id"]
        checks = (
            client.get(f"{API}/surveys/{sid}/results", headers=setup["h"]),
            client.post(f"{API}/surveys/{sid}/analysis", headers=setup["h"]),
            client.post(f"{API}/surveys/{sid}/report", headers=setup["h"]),
        )
        assert [response.status_code for response in checks] == [404, 404, 404]
    finally:
        with SessionLocal() as db:
            db.delete(db.get(Universities, other_university_id))
            db.commit()


def test_permissions(client, make_user, filled):
    sid = filled["survey"]["id"]
    student = auth(client, make_user("student"))
    assert client.get(f"{API}/surveys/{sid}/results", headers=student).status_code == 403
    assert client.get(f"{API}/surveys/{sid}/results").status_code == 401
    dean = auth(client, make_user("dean", faculty_id=_faculty_id(filled)))      # can view, cannot generate
    assert client.get(f"{API}/surveys/{sid}/results", headers=dean).status_code == 200
    assert client.post(f"{API}/surveys/{sid}/analysis", headers=dean).status_code == 403
    assert client.post(f"{API}/surveys/{sid}/report", headers=dean).status_code == 403
    officer = auth(client, make_user("quality_officer", faculty_id=_faculty_id(filled)))
    assert client.post(f"{API}/surveys/{sid}/report", headers=officer).status_code == 200
    assert client.get(f"{API}/surveys/99999999/results", headers=filled["h"]).status_code == 404


def test_one_answer_box_with_several_comments(client, setup):
    s = make_survey(client, setup)
    respond(client, s["public_token"], 0, {
        "liked": "1-الشرح ممتاز والدكتور متعاون\n2-التطبيق العملي مفيد",
        "disliked": "1- لا شئ 2- لا يوجد 3- المنهج كبير",
        "suggestion": "- تسهيل الامتحانات\n- لا شئ"})
    qs = {q["kind"]: q for q in client.get(f"{API}/surveys/{s['id']}/results", headers=setup["h"]).json()["open_questions"]}
    assert (qs["liked"]["count"], qs["liked"]["items"]) == (1, 2)            # one student, two comments
    assert [c["text"] for c in qs["liked"]["comments"]] == ["الشرح ممتاز والدكتور متعاون", "التطبيق العملي مفيد"]
    assert (qs["disliked"]["items"], qs["disliked"]["none_count"]) == (3, 2)
    assert [c["text"] for c in qs["disliked"]["comments"]] == ["المنهج كبير"]
    assert (qs["suggestion"]["items"], qs["suggestion"]["none_count"]) == (2, 1)
    client.post(f"{API}/surveys/{s['id']}/analysis", headers=setup["h"])
    with SessionLocal() as db:   # still exactly one sentiment per stored answer
        n = db.execute(text("SELECT count(*) FROM feedback f JOIN sentiment_results r ON r.feedback_id=f.id WHERE f.survey_id=:i"), {"i": s["id"]}).scalar_one()
    assert n == 3
    doc = Document(BytesIO(client.post(f"{API}/surveys/{s['id']}/report", headers=setup["h"]).content))
    paras = [p.text for p in doc.paragraphs]
    assert "الشرح ممتاز والدكتور متعاون" in paras and "التطبيق العملي مفيد" in paras   # separate bullets


def _widths(table):
    from docx.oxml.ns import qn
    return [int(g.get(qn("w:w"))) for g in table._tbl.tblGrid.findall(qn("w:gridCol"))]


def test_report_layout_matches_the_faculty_template(client, filled):
    """The numbers below are the specification of the faculty's final sample (twips, half-points)."""
    from docx.oxml.ns import qn
    doc = Document(BytesIO(client.post(f"{API}/surveys/{filled['survey']['id']}/report", headers=filled["h"]).content))
    sec = doc.sections[0]
    # page setup
    assert [int(x.twips) for x in (sec.top_margin, sec.bottom_margin, sec.left_margin, sec.right_margin,
                                   sec.header_distance, sec.footer_distance)] == [450, 620, 900, 900, 360, 330]
    assert (int(sec.page_width.twips), int(sec.page_height.twips)) == (12240, 15840)
    pg = sec._sectPr.find(qn("w:pgBorders"))
    assert (pg.get(qn("w:offsetFrom")), pg.get(qn("w:display")), pg.get(qn("w:zOrder"))) == ("page", "allPages", "front")
    assert [(e.tag.split("}")[1], e.get(qn("w:val")), e.get(qn("w:sz")), e.get(qn("w:space"))) for e in pg] == [
        ("top", "thinThickSmallGap", "24", "14"), ("left", "thinThickSmallGap", "24", "14"),
        ("bottom", "thickThinSmallGap", "24", "14"), ("right", "thickThinSmallGap", "24", "14")]
    # tables: header, info, questions p.1, questions p.2, signatures - all 10440 wide
    assert len(doc.tables) == 5
    widths = [_widths(t) for t in doc.tables]
    assert widths[0] == [4127, 2186, 4127] and widths[1] == [4039, 1761, 2175, 2465]
    assert widths[2] == [580, 5223, 673, 673, 673, 673, 673, 1272]
    assert widths[3] == [714, 3390, 1004, 1004, 1004, 1004, 1004, 1316] and widths[4] == [4462, 1516, 4462]
    assert all(sum(w) in (10440,) for w in widths)
    header_text = " ".join(c.text for r in doc.tables[0].rows for c in r.cells)
    assert "Beni-Suef University" in header_text and "وحدة ضمان الجودة" in header_text   # header block on page 1
    # page 1 holds questions 1-12, page 2 starts with the 'أساليب التقييم' section
    nums = lambda t: [c.text for r in t.rows for c in r.cells if c.text.endswith(".") and c.text[:-1].isdigit()]
    assert nums(doc.tables[2])[0] == "1." and nums(doc.tables[2])[-1] == "12." and nums(doc.tables[3])[0] == "13."
    assert "أساليب التقييم" in doc.tables[3].rows[2].cells[0].text and "تقييم أهداف" in doc.tables[2].rows[2].cells[0].text
    for ti in (2, 3):   # the two header rows are repeated at the top of both tables
        assert "الاستجابة (%)" in doc.tables[ti].rows[0].cells[2].text and "أوافق بشدة" in doc.tables[ti].rows[1].cells[2].text
    # fonts / colors: (table, expected half-point sizes for header, section row, body)
    def first_run(cell):
        return cell.paragraphs[0].runs[0]
    for ti, (head, section, body) in ((2, (16, 24, 20)), (3, (21, 26, 23))):
        t = doc.tables[ti]
        assert int(first_run(t.rows[1].cells[2]).font.size.pt * 2) == head
        sec_run = first_run(t.rows[2].cells[0])
        assert (int(sec_run.font.size.pt * 2), str(sec_run.font.color.rgb), sec_run.font.bold) == (section, "C00000", True)
        q_row = t.rows[3].cells
        assert int(first_run(q_row[1]).font.size.pt * 2) == body and str(first_run(q_row[-1]).font.color.rgb) == "0070C0"
        assert 'w:fill="FFFF00"' in t.rows[2].cells[0]._tc.xml
    heights = [r._tr.xpath("./w:trPr/w:trHeight/@w:val") for r in doc.tables[2].rows]
    assert heights[2] == [] and heights[3] == ["530"]               # yellow rows keep natural height, question rows >= 530
    assert all(r._tr.xpath("./w:trPr/w:trHeight") == [] for r in doc.tables[3].rows)
    # headings, colors, the 1pt page-break paragraph
    paras = {p.text: p for p in doc.paragraphs}
    for title in ("الجزء الأول: (أسئلة محددة الإجابات)", "الجزء الثاني: (أسئلة مفتوحة)"):
        run = paras[title].runs[0]
        assert (str(run.font.color.rgb), run.font.bold, run.font.underline, run.font.size.pt) == ("0070C0", True, True, 12)
    title_run = paras["تحليل استبانة مقرر دراسي"].runs[0]
    assert (title_run.font.size.pt, str(title_run.font.color.rgb)) == (22, "0070C0")
    q = next(p for t, p in paras.items() if t.startswith("ما الذي أعجبك"))
    assert (str(q.runs[0].font.color.rgb), q.runs[0].font.size.pt, q.runs[0].font.bold) == ("C00000", 12, True)
    assert str(q.runs[1].font.color.rgb) == "595959"
    end = paras["-------- نهاية التحليل -----------"].runs[0]
    assert end.font.color.rgb is None                                # the end marker is black in the sample
    breaks = [p for p in doc.paragraphs if p._p.xpath("./w:pPr/w:pageBreakBefore")]
    assert len(breaks) == 1 and breaks[0].runs[0].font.size.pt == 1
    # numbers, notes, footer
    body = "\n".join(p.text for p in doc.paragraphs)
    assert "(الفصل الثاني العام الأكاديمي" in body and "الفصل الدراسي الفصل" not in body
    assert "".join(p.text for p in sec.footer.paragraphs).startswith("صفحة ")
    # XML hygiene: inside every run, color must come before sz and rtl (otherwise some programs drop the color)
    for rpr in doc.element.iter(qn("w:rPr")):
        names = [c.tag.split("}")[1] for c in rpr]
        for a, b in (("color", "sz"), ("sz", "szCs"), ("szCs", "u"), ("u", "rtl")):
            if a in names and b in names:
                assert names.index(a) < names.index(b), names

 

def test_faculty_member_only_sees_assigned_course_surveys(client, setup, make_user):
    make_survey(client, setup)
    items = surveys_of(client, setup)
    first = next(item for item in items if item["course_code"].endswith("C1"))
    second = next(item for item in items if item["course_code"].endswith("C2"))

    email = make_user(
        "faculty_member", faculty_id=setup["faculty_id"],
        department_id=setup["department_id"], program_id=setup["program_id"],
    )
    headers = auth(client, email)
    user_id = decode_access_token(headers["Authorization"].split()[1])
    with SessionLocal() as db:
        university_id = db.scalar(select(Faculties.university_id).where(Faculties.id == setup["faculty_id"]))
        member = FacultyMembers(
            user_id=user_id, university_id=university_id,
            employee_code="T_EMP_" + uuid.uuid4().hex[:8],
        )
        db.add(member)
        db.flush()
        section_id = db.scalar(select(Surveys.course_section_id).where(Surveys.id == first["id"]))
        db.add(InstructorAssignments(faculty_member_id=member.id, course_section_id=section_id))
        db.commit()

    visible = client.get(f"{API}/surveys", headers=headers)
    assert visible.status_code == 200
    assert [item["id"] for item in visible.json()] == [first["id"]]
    assert client.get(f"{API}/surveys/{first['id']}/results", headers=headers).status_code == 200
    assert client.get(f"{API}/surveys/{second['id']}/results", headers=headers).status_code == 404

 

def test_department_head_only_sees_surveys_in_assigned_department(client, setup, make_user):
    make_survey(client, setup)
    suffix = setup["t"] + "OTHER"
    faculty_id = setup["faculty_id"]
    department = client.post(f"{API}/departments", headers=setup["h"], json={
        "faculty_id": faculty_id, "name": "قسم آخر داخل الكلية", "code": suffix + "D",
    })
    assert department.status_code == 201, department.text
    program = client.post(f"{API}/programs", headers=setup["h"], json={
        "department_id": department.json()["id"], "name": "برنامج آخر", "code": suffix + "P",
    })
    assert program.status_code == 201, program.text
    with SessionLocal() as db:
        university_id = db.scalar(select(Faculties.university_id).where(Faculties.id == faculty_id))
        db.add(Courses(
            university_id=university_id, department_id=department.json()["id"],
            course_code=suffix, name="مقرر القسم الآخر",
        ))
        db.commit()

    schedule_file = make_xlsx({"الجدول": [["course_code"], [suffix]]})
    other_upload = upload(client, setup, data=schedule_file, program_id=program.json()["id"])
    assert other_upload.status_code == 201, other_upload.text
    generated = generate(client, setup, other_upload.json()["id"])
    assert generated.status_code == 200, generated.text
    other_survey = next(item for item in surveys_of(client, setup) if item["course_code"] == suffix)
    own_survey = next(item for item in surveys_of(client, setup) if item["course_code"].endswith("C1"))

    head_email = make_user(
        "dept_head", faculty_id=setup["faculty_id"], department_id=setup["department_id"]
    )
    head = auth(client, head_email)
    visible = client.get(f"{API}/surveys", headers=head)
    assert visible.status_code == 200
    visible_ids = {item["id"] for item in visible.json()}
    assert own_survey["id"] in visible_ids
    assert other_survey["id"] not in visible_ids
    assert client.get(f"{API}/surveys/{own_survey['id']}/results", headers=head).status_code == 200
    assert client.get(f"{API}/surveys/{other_survey['id']}/results", headers=head).status_code == 404
