"""Survey generation (template -> one survey per course) and anonymous response handling."""
import datetime as dt
import secrets

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import respondent_hash
from app.services.survey_access import survey_scope_clause
from app.models import (AcademicYears, Courses, CourseSections, Enrollments, Feedback, ScheduleEntries,
                        ScheduleUploads, SemesterSurveyCycles, Semesters, SurveyAnswers, SurveyGenerationBatches,
                        SurveyQuestionOptions, SurveyQuestionSnapshotOptions, SurveyQuestions, SurveyResponses,
                        Surveys, SurveyTemplateQuestions, SurveyTemplateSections, SurveyTemplates)

MAX_TEXT = 2000
CHOICE_TYPES = {"likert", "single_choice", "yes_no"}


class SurveyError(Exception):
    def __init__(self, code, status=422):
        self.code, self.status = code, status
        super().__init__(code)


class _Safe(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def fill(pattern: str | None, values: dict) -> str | None:
    if not pattern:
        return pattern
    try:
        return pattern.format_map(_Safe(values))
    except (ValueError, IndexError):
        return pattern


def effective_status(s: Surveys, now: dt.datetime | None = None) -> str:
    """draft | scheduled | open | closed - what the public actually sees right now."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if s.status in ("closed", "archived"):
        return "closed"
    if s.status == "draft":
        return "draft"
    if s.close_at and now > s.close_at:
        return "closed"
    if s.open_at and now < s.open_at:
        return "scheduled"
    return "open"


# ------------------------------------------------------------------ generation
def generate_surveys(db: Session, *, university_id: int, user_id: int, upload_id: int, template_id: int,
                     open_at: dt.datetime | None, close_at: dt.datetime | None) -> dict:
    upload = db.get(ScheduleUploads, upload_id)
    if upload is None or upload.university_id != university_id:
        raise SurveyError("not_found", 404)
    tpl = db.get(SurveyTemplates, template_id)
    if tpl is None or tpl.university_id != university_id or not tpl.is_active:
        raise SurveyError("invalid_template")
    if open_at and close_at and close_at <= open_at:
        raise SurveyError("invalid_dates")

    sem, year = db.execute(select(Semesters, AcademicYears).join(AcademicYears)
                           .where(Semesters.id == upload.semester_id)).one()
    entries = db.scalars(select(ScheduleEntries).where(
        ScheduleEntries.schedule_upload_id == upload_id)).all()
    usable = [e for e in entries if e.match_status in ("matched", "manual") and e.course_section_id]
    not_ready = len(entries) - len(usable)
    by_section: dict[int, list[ScheduleEntries]] = {}
    for e in usable:
        by_section.setdefault(e.course_section_id, []).append(e)

    sections = db.scalars(select(SurveyTemplateSections).where(
        SurveyTemplateSections.template_id == tpl.id).order_by(SurveyTemplateSections.display_order)).all()
    section_title = {s.id: s.title for s in sections}
    questions = db.scalars(select(SurveyTemplateQuestions).where(
        SurveyTemplateQuestions.template_id == tpl.id).order_by(SurveyTemplateQuestions.display_order)).all()
    if not questions:
        raise SurveyError("template_empty")
    options = {}
    for o in db.scalars(select(SurveyQuestionOptions).where(
            SurveyQuestionOptions.question_id.in_([q.id for q in questions])).order_by(SurveyQuestionOptions.display_order)):
        options.setdefault(o.question_id, []).append(o)

    cycle = db.scalars(select(SemesterSurveyCycles).where(
        SemesterSurveyCycles.semester_id == sem.id, SemesterSurveyCycles.template_id == tpl.id)).first()
    if cycle is None:
        cycle = SemesterSurveyCycles(university_id=university_id, semester_id=sem.id, template_id=tpl.id,
                                     open_date=open_at.date() if open_at else None,
                                     close_date=close_at.date() if close_at else None,
                                     status="open", created_by=user_id)
        db.add(cycle)
    batch = SurveyGenerationBatches(
        university_id=university_id, semester_id=sem.id, template_id=tpl.id, schedule_upload_id=upload.id,
        source_type="schedule", output_mode="internal", open_at=open_at, close_at=close_at, status="running",
        total_expected=len(by_section), total_created=0, requested_by=user_id)
    db.add(batch)
    db.flush()
    batch.cycle_id = cycle.id

    now = dt.datetime.now(dt.timezone.utc)
    status = "open" if (open_at is None or open_at <= now) else "scheduled"
    created, skipped, created_ids = 0, 0, []
    for section_id, rows in by_section.items():
        already = db.scalars(select(Surveys.id).where(
            Surveys.course_section_id == section_id, Surveys.template_id == tpl.id,
            Surveys.semester_id == sem.id, Surveys.status != "archived").limit(1)).first()
        if already:
            skipped += 1
            continue
        section = db.get(CourseSections, section_id)
        course = db.get(Courses, section.course_id)
        instructors = "، ".join(dict.fromkeys(r.raw_instructor for r in rows if r.raw_instructor))
        values = {"course_name": course.name, "course_code": course.course_code, "semester": sem.name,
                  "academic_year": year.name, "instructors": instructors, "section": section.section_code}
        survey = Surveys(
            university_id=university_id, template_id=tpl.id, template_version=tpl.version, semester_id=sem.id,
            course_section_id=section_id, program_id=upload.program_id, generation_batch_id=batch.id,
            title=(fill(tpl.title_pattern, values) or course.name)[:300], description=fill(tpl.intro_pattern, values),
            is_anonymous=tpl.is_anonymous_default, status=status, open_at=open_at, close_at=close_at,
            public_token=secrets.token_urlsafe(16), created_by=user_id)
        db.add(survey)
        db.flush()
        for q in questions:
            sq = SurveyQuestions(
                survey_id=survey.id, template_question_id=q.id, section_title=section_title.get(q.section_id),
                question_text=q.question_text, question_type=q.question_type, is_required=q.is_required,
                scale_min=q.scale_min, scale_max=q.scale_max, display_order=q.display_order,
                criteria_id=q.criteria_id, kpi_id=q.kpi_id)
            db.add(sq)
            db.flush()
            for o in options.get(q.id, []):
                db.add(SurveyQuestionSnapshotOptions(question_id=sq.id, option_text=o.option_text,
                                                     option_value=o.option_value, display_order=o.display_order))
        created += 1
        created_ids.append(survey.id)

    batch.total_created = created
    batch.status = "completed"
    batch.completed_at = now
    db.commit()
    return {"batch_id": batch.id, "created": created, "skipped_existing": skipped,
            "entries_not_ready": not_ready, "survey_ids": created_ids}


# ------------------------------------------------------------------ public view
def public_view(db: Session, survey: Surveys) -> dict:
    st = effective_status(survey)
    out = {"title": survey.title, "description": survey.description, "status": st,
           "open_at": survey.open_at, "close_at": survey.close_at, "sections": []}
    if st != "open":
        return out
    qs = db.scalars(select(SurveyQuestions).where(SurveyQuestions.survey_id == survey.id)
                    .order_by(SurveyQuestions.display_order, SurveyQuestions.id)).all()
    opts = {}
    for o in db.scalars(select(SurveyQuestionSnapshotOptions).where(
            SurveyQuestionSnapshotOptions.question_id.in_([q.id for q in qs]))
            .order_by(SurveyQuestionSnapshotOptions.display_order)):
        opts.setdefault(o.question_id, []).append({"id": o.id, "text": o.option_text})
    for q in qs:
        title = q.section_title or ""
        if not out["sections"] or out["sections"][-1]["title"] != title:
            out["sections"].append({"title": title, "questions": []})
        out["sections"][-1]["questions"].append({
            "id": q.id, "text": q.question_text, "type": q.question_type,
            "required": q.is_required, "options": opts.get(q.id, [])})
    return out


# ------------------------------------------------------------------ submit
def submit_response(db: Session, survey: Surveys, client_token: str, answers: list[dict]) -> None:
    """answers: [{question_id, option_id?, text?, number?}]. Raises SurveyError."""
    if effective_status(survey) != "open":
        raise SurveyError("not_open", 403)
    qs = {q.id: q for q in db.scalars(select(SurveyQuestions).where(SurveyQuestions.survey_id == survey.id))}
    opts = {o.id: o for o in db.scalars(select(SurveyQuestionSnapshotOptions).where(
        SurveyQuestionSnapshotOptions.question_id.in_(list(qs))))}

    seen, rows = set(), []
    for a in answers:
        q = qs.get(a["question_id"])
        if q is None or q.id in seen:
            raise SurveyError("invalid_answer")
        seen.add(q.id)
        text = (a.get("text") or "").strip()
        if len(text) > MAX_TEXT:
            raise SurveyError("text_too_long")
        if q.question_type in CHOICE_TYPES:
            if a.get("option_id") is None:
                continue  # unanswered; the required check below catches it
            o = opts.get(a["option_id"])
            if o is None or o.question_id != q.id:
                raise SurveyError("invalid_answer")
            rows.append((q, {"selected_option_id": o.id, "answer_numeric": o.option_value}))
        elif q.question_type == "number":
            if a.get("number") is None:
                continue
            rows.append((q, {"answer_numeric": a["number"]}))
        elif text:
            rows.append((q, {"answer_text": text}))
    answered = {q.id for q, _ in rows}
    if any(q.is_required and q.id not in answered for q in qs.values()):
        raise SurveyError("missing_required")

    section = db.get(CourseSections, survey.course_section_id) if survey.course_section_id else None
    try:
        response = SurveyResponses(
            survey_id=survey.id, student_id=None, respondent_hash=respondent_hash(survey.id, client_token),
            source="internal", language="ar")
        db.add(response)
        db.flush()
        for q, fields in rows:
            ans = SurveyAnswers(response_id=response.id, question_id=q.id, **fields)
            db.add(ans)
            db.flush()
            if fields.get("answer_text"):  # open comments feed the sentiment / topic analysis later
                db.add(Feedback(university_id=survey.university_id, student_id=None,
                                course_section_id=section.id if section else None, comment=fields["answer_text"],
                                language="ar", feedback_category="survey_open_question", is_anonymous=True,
                                survey_answer_id=ans.id, survey_id=survey.id))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise SurveyError("already_submitted", 409)


# ------------------------------------------------------------------ listing
def list_surveys(db: Session, university_id: int, semester_id: int | None = None,
                 scope: dict | None = None) -> list[dict]:
    stmt = (select(Surveys, CourseSections, Courses)
            .outerjoin(CourseSections, CourseSections.id == Surveys.course_section_id)
            .outerjoin(Courses, Courses.id == CourseSections.course_id)
            .where(Surveys.university_id == university_id, Surveys.status != "archived")
            .order_by(Surveys.id.desc()))
    if scope is not None:
        stmt = stmt.where(survey_scope_clause(scope))
    if semester_id:
        stmt = stmt.where(Surveys.semester_id == semester_id)
    rows = db.execute(stmt).all()
    resp = dict(db.execute(select(SurveyResponses.survey_id, func.count())
                           .group_by(SurveyResponses.survey_id)).all())
    enrolled = dict(db.execute(select(Enrollments.course_section_id, func.count())
                               .where(Enrollments.enrollment_status.notin_(["dropped", "withdrawn"]))
                               .group_by(Enrollments.course_section_id)).all())
    out = []
    for s, sec, c in rows:
        n_resp, n_enr = resp.get(s.id, 0), enrolled.get(s.course_section_id, 0)
        out.append({
            "id": s.id, "title": s.title, "semester_id": s.semester_id,
            "course_code": c.course_code if c else None, "course_name": c.name if c else None,
            "section_code": sec.section_code if sec else None,
            "status": s.status, "effective_status": effective_status(s),
            "open_at": s.open_at, "close_at": s.close_at, "public_token": s.public_token,
            "response_count": n_resp, "enrolled_count": n_enr,
            "response_rate": round(100 * n_resp / n_enr, 1) if n_enr else None,
        })
    return out
