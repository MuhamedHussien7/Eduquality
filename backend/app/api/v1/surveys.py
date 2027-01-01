import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.database import get_db
from app.models import CourseSections, Courses, ScheduleEntries, ScheduleUploads, SurveyQuestions, SurveyResponses, Surveys, SurveyTemplateQuestions, SurveyTemplates, Users
from app.services.importer import FileError
from app.services.schedule import ScheduleError, create_schedule, fix_entry, schedule_view
from app.services.surveys import SurveyError, generate_surveys, list_surveys
from app.services.users import get_single_user_university_id
from app.services.survey_access import course_scope_clause, get_user_survey_scope, schedule_scope_allows, survey_scope_clause

router = APIRouter(tags=["surveys"])
MAX_BYTES = 5 * 1024 * 1024
generator = require_permission("survey.generate")
viewer = require_any_permission("survey.generate", "survey.view_results")


def university_of(db: Session, user: Users) -> int:
    university_id = get_single_user_university_id(db, user.id)
    if university_id is None:
        raise HTTPException(403, "ambiguous_university")
    return university_id



def _access_scope(db: Session, user: Users, permission_codes: set[str]):
    university_id = university_of(db, user)
    scope = get_user_survey_scope(db, user.id, permission_codes)
    if scope is None:
        raise HTTPException(403, "ambiguous_university")
    return university_id, scope


def _visible_upload(db: Session, upload_id: int, university_id: int, scope: dict) -> ScheduleUploads:
    upload = db.get(ScheduleUploads, upload_id)
    if (upload is None or upload.university_id != university_id
            or not schedule_scope_allows(db, scope, upload.program_id, upload.department_id)):
        raise HTTPException(404, "not_found")
    return upload


def _raise(e):
    if isinstance(e, ScheduleError):
        raise HTTPException(404 if e.code == "not_found" else 422, e.code)
    raise HTTPException(getattr(e, "status", 422), e.code)


# ---------------------------------------------------------------- templates
@router.get("/survey-templates")
def templates(db: Session = Depends(get_db), user: Users = Depends(generator)):
    uid, _scope = _access_scope(db, user, {"survey.generate"})
    counts = dict(db.execute(select(SurveyTemplateQuestions.template_id, func.count())
                             .group_by(SurveyTemplateQuestions.template_id)).all())
    rows = db.scalars(select(SurveyTemplates).where(SurveyTemplates.university_id == uid,
                                                    SurveyTemplates.is_active.is_(True)).order_by(SurveyTemplates.id))
    return [{"id": t.id, "name": t.name, "version": t.version, "language": t.language,
             "question_count": counts.get(t.id, 0)} for t in rows]


@router.get("/courses")
def courses(db: Session = Depends(get_db), user: Users = Depends(generator)):
    """Compact course list limited to the generator's assigned academic scope."""
    uid, scope = _access_scope(db, user, {"survey.generate"})
    rows = db.execute(select(Courses.id, Courses.course_code, Courses.name).where(
        Courses.university_id == uid, Courses.is_active.is_(True),
        course_scope_clause(scope)).order_by(Courses.course_code))
    return [{"id": i, "code": c, "name": n} for i, c, n in rows]


# ---------------------------------------------------------------- schedules
@router.post("/schedules", status_code=201)
async def upload_schedule(
    file: UploadFile = File(...), semester_id: int = Form(...), program_id: int | None = Form(None),
    department_id: int | None = Form(None), level: int | None = Form(None),
    db: Session = Depends(get_db), user: Users = Depends(generator),
):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "xlsx_only")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    uid, scope = _access_scope(db, user, {"survey.generate"})
    if not schedule_scope_allows(db, scope, program_id, department_id):
        raise HTTPException(404, "not_found")
    try:
        upload_id = create_schedule(db, uid, user.id, data, file.filename, semester_id=semester_id,
                                    program_id=program_id, department_id=department_id, level=level)
    except ScheduleError as e:
        db.rollback()
        _raise(e)
    except FileError:
        db.rollback()
        raise HTTPException(422, "invalid_file")
    return schedule_view(db, upload_id, uid)


@router.get("/schedules/{upload_id}")
def get_schedule(upload_id: int, db: Session = Depends(get_db), user: Users = Depends(generator)):
    uid, scope = _access_scope(db, user, {"survey.generate"})
    _visible_upload(db, upload_id, uid, scope)
    view = schedule_view(db, upload_id, uid)
    if view is None:
        raise HTTPException(404, "not_found")
    return view


class FixIn(BaseModel):
    course_id: int
    section_code: str | None = None


@router.patch("/schedule-entries/{entry_id}")
def fix_schedule_entry(entry_id: int, data: FixIn, db: Session = Depends(get_db), user: Users = Depends(generator)):
    uid, scope = _access_scope(db, user, {"survey.generate"})
    upload = db.scalars(select(ScheduleUploads).join(
        ScheduleEntries, ScheduleEntries.schedule_upload_id == ScheduleUploads.id
    ).where(ScheduleEntries.id == entry_id)).first()
    if (upload is None or upload.university_id != uid
            or not schedule_scope_allows(db, scope, upload.program_id, upload.department_id)):
        raise HTTPException(404, "not_found")
    try:
        fix_entry(db, uid, entry_id, data.course_id, data.section_code)
    except ScheduleError as e:
        db.rollback()
        _raise(e)
    return {"ok": True}


class GenerateIn(BaseModel):
    template_id: int
    open_at: dt.datetime | None = None
    close_at: dt.datetime | None = None


@router.post("/schedules/{upload_id}/generate")
def generate(upload_id: int, data: GenerateIn, db: Session = Depends(get_db), user: Users = Depends(generator)):
    uid, scope = _access_scope(db, user, {"survey.generate"})
    _visible_upload(db, upload_id, uid, scope)
    try:
        return generate_surveys(db, university_id=uid, user_id=user.id, upload_id=upload_id,
                                template_id=data.template_id, open_at=data.open_at, close_at=data.close_at)
    except SurveyError as e:
        db.rollback()
        _raise(e)


# ---------------------------------------------------------------- surveys
@router.get("/surveys")
def surveys(semester_id: int | None = None, db: Session = Depends(get_db), user: Users = Depends(viewer)):
    uid, scope = _access_scope(
        db, user, {"survey.view_results", "survey.analyze", "survey.generate"}
    )
    return list_surveys(db, uid, semester_id, scope)


class SurveyPatch(BaseModel):
    status: str | None = Field(None, pattern="^(open|closed)$")
    open_at: dt.datetime | None = None
    close_at: dt.datetime | None = None


def _own_survey(db, user, survey_id) -> Surveys:
    uid, scope = _access_scope(db, user, {"survey.generate"})
    s = db.scalars(select(Surveys).where(
        Surveys.id == survey_id, Surveys.university_id == uid, survey_scope_clause(scope)
    )).first()
    if s is None:
        raise HTTPException(404, "not_found")
    return s


@router.patch("/surveys/{survey_id}")
def patch_survey(survey_id: int, data: SurveyPatch, db: Session = Depends(get_db), user: Users = Depends(generator)):
    s = _own_survey(db, user, survey_id)
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(s, key, value)
    if s.open_at and s.close_at and s.close_at <= s.open_at:
        db.rollback()
        raise HTTPException(422, "invalid_dates")
    db.commit()
    return {"ok": True}


@router.delete("/surveys/{survey_id}", status_code=204)
def delete_survey(survey_id: int, db: Session = Depends(get_db), user: Users = Depends(generator)):
    s = _own_survey(db, user, survey_id)
    if db.scalar(select(func.count()).select_from(SurveyResponses).where(SurveyResponses.survey_id == s.id)):
        raise HTTPException(409, "has_responses")
    db.execute(delete(Surveys).where(Surveys.id == s.id))  # the database cascades to questions / options
    db.commit()
