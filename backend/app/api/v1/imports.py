from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Users
from app.services.import_template import build_template
from app.services.importer import FileError, run_import
from app.services.users import get_user_roles
from app.services.survey_access import get_user_academic_scope

router = APIRouter(prefix="/import", tags=["import"])
MAX_BYTES = 5 * 1024 * 1024
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _university_id(db: Session, user: Users) -> int:
    roles = get_user_roles(db, user.id)
    if not roles:
        raise HTTPException(403, "forbidden")
    university_ids = {role.get("university_id") for role in roles}
    if None in university_ids or len(university_ids) != 1:
        raise HTTPException(403, "ambiguous_university")
    return next(iter(university_ids))



def _scope(db: Session, user: Users) -> dict:
    scope = get_user_academic_scope(db, user.id, {"data.import"})
    if scope is None:
        raise HTTPException(403, "ambiguous_university")
    return scope


async def _read(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "xlsx_only")
    data = await file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    return data


@router.get("/template")
def download_template(db: Session = Depends(get_db), user: Users = Depends(require_permission("data.import"))):
    content = build_template(db, _university_id(db, user), _scope(db, user))
    return Response(content, media_type=XLSX,
                    headers={"Content-Disposition": 'attachment; filename="eduquality_import_template.xlsx"'})


def _run(db, user, data, commit):
    try:
        return run_import(db, _university_id(db, user), data, commit=commit, user_id=user.id, scope=_scope(db, user))
    except FileError:
        raise HTTPException(422, "invalid_file")


@router.post("/preview")
async def preview(file: UploadFile = File(...), db: Session = Depends(get_db),
                  user: Users = Depends(require_permission("data.import"))):
    """Checks the file and reports what would happen. Saves nothing."""
    return _run(db, user, await _read(file), commit=False)


@router.post("/commit")
async def commit(file: UploadFile = File(...), db: Session = Depends(get_db),
                 user: Users = Depends(require_permission("data.import"))):
    """Imports the file. Saves only if there is not a single error."""
    return _run(db, user, await _read(file), commit=True)
