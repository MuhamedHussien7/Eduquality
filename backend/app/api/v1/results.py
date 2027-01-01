from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import require_any_permission, require_permission
from app.core.database import get_db
from app.models import GeneratedReports, Surveys, Users
from app.services.analysis import compute_results, public, save_run
from app.services.report_docx import build_report
from app.services.users import get_single_user_university_id

router = APIRouter(tags=["results"])
viewer = require_any_permission("survey.view_results", "survey.analyze", "survey.generate")
analyzer = require_permission("survey.analyze")
reporter = require_permission("report.generate")
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _survey(db: Session, user: Users, survey_id: int) -> Surveys:
    university_id = get_single_user_university_id(db, user.id)
    s = db.get(Surveys, survey_id)
    if s is None or university_id is None or s.university_id != university_id:
        raise HTTPException(404, "not_found")
    return s


@router.get("/surveys/{survey_id}/results")
def results(survey_id: int, db: Session = Depends(get_db), user: Users = Depends(viewer)):
    """Live numbers (nothing is saved)."""
    return public(compute_results(db, _survey(db, user, survey_id)))


@router.post("/surveys/{survey_id}/analysis")
def run_analysis(survey_id: int, db: Session = Depends(get_db), user: Users = Depends(analyzer)):
    """Computes the results and stores them as an analysis run (statistics + comment sentiment / topics)."""
    s = _survey(db, user, survey_id)
    r = compute_results(db, s)
    run = save_run(db, s, r, user.id)
    return {"run_id": run.id, **public(r)}


@router.post("/surveys/{survey_id}/report")
def make_report(survey_id: int, db: Session = Depends(get_db), user: Users = Depends(reporter)):
    """Saves an analysis run and returns the Word report built from it."""
    s = _survey(db, user, survey_id)
    r = compute_results(db, s)
    run = save_run(db, s, r, user.id)
    data = build_report(r)
    shown = public(r)
    row = GeneratedReports(
        university_id=s.university_id, report_kind="survey_analysis", survey_analysis_run_id=run.id,
        title=f"تحليل استبانة مقرر {r['course_name']} ({r['course_code']}) - {r['semester']} {r['year']}"[:300],
        content=shown, output_format="docx", status="draft", generated_by=user.id)
    db.add(row)
    db.commit()
    name = f"survey_analysis_{r['course_code'] or s.id}.docx"
    return Response(data, media_type=DOCX, headers={
        "Content-Disposition": f'attachment; filename="{name}"', "X-Report-Id": str(row.id),
        "Access-Control-Expose-Headers": "Content-Disposition, X-Report-Id"})
