from decimal import Decimal, InvalidOperation
from io import BytesIO

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from openpyxl import Workbook, load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.models import Users
from app.services.users import get_single_user_university_id
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.crud import make_crud_router
from app.models import (
    ComplianceCheckRuns, Criteria, Evidence, EvidenceRequirements, Kpis, KpiValues,
    QualityAssessments, QualityFrameworks, Standards, SurveyQuestions, SurveyTemplateQuestions, Universities,
)

router = APIRouter()



def _quality_university_id(db: Session, user: Users) -> int:
    university_id = get_single_user_university_id(db, user.id)
    if university_id is None:
        raise HTTPException(403, "ambiguous_university")
    return university_id


def _framework_scope(db, user):
    return QualityFrameworks.university_id == _quality_university_id(db, user)


def _standard_scope(db, user):
    return Standards.framework_id.in_(
        select(QualityFrameworks.id).where(
            QualityFrameworks.university_id == _quality_university_id(db, user)
        )
    )


def _criterion_scope(db, user):
    return Criteria.standard_id.in_(
        select(Standards.id).join(
            QualityFrameworks, QualityFrameworks.id == Standards.framework_id
        ).where(QualityFrameworks.university_id == _quality_university_id(db, user))
    )


def _kpi_scope(db, user):
    return Kpis.criteria_id.in_(
        select(Criteria.id).join(Standards, Standards.id == Criteria.standard_id)
        .join(QualityFrameworks, QualityFrameworks.id == Standards.framework_id)
        .where(QualityFrameworks.university_id == _quality_university_id(db, user))
    )


def _validate_framework_create(db, data, user):
    if db.get(Universities, data.university_id) is None:
        raise HTTPException(422, "invalid_reference")
    if data.university_id != _quality_university_id(db, user):
        raise HTTPException(404, "not_found")


def _validate_standard_create(db, data, user):
    framework = db.get(QualityFrameworks, data.framework_id)
    if framework is None:
        raise HTTPException(422, "invalid_reference")
    if framework.university_id != _quality_university_id(db, user):
        raise HTTPException(404, "not_found")


def _validate_criterion_create(db, data, user):
    standard = db.get(Standards, data.standard_id)
    if standard is None:
        raise HTTPException(422, "invalid_reference")
    if db.scalar(select(QualityFrameworks.id).join(
        Standards, Standards.framework_id == QualityFrameworks.id
    ).where(
        Standards.id == data.standard_id,
        QualityFrameworks.university_id == _quality_university_id(db, user),
    )) is None:
        raise HTTPException(404, "not_found")


def _validate_kpi_create(db, data, user):
    criterion = db.get(Criteria, data.criteria_id)
    if criterion is None:
        raise HTTPException(422, "invalid_reference")
    if db.scalar(select(QualityFrameworks.id).join(
        Standards, Standards.framework_id == QualityFrameworks.id
    ).join(Criteria, Criteria.standard_id == Standards.id).where(
        Criteria.id == data.criteria_id,
        QualityFrameworks.university_id == _quality_university_id(db, user),
    )) is None:
        raise HTTPException(404, "not_found")


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class FrameworkCreate(BaseModel):
    university_id: int
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    version: str | None = Field(None, max_length=50)
    is_active: bool = True


class FrameworkUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    version: str | None = Field(None, max_length=50)
    is_active: bool | None = None


class FrameworkOut(FrameworkCreate, Out):
    id: int


class StandardCreate(BaseModel):
    framework_id: int
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


class StandardUpdate(BaseModel):
    code: str | None = Field(None, min_length=1, max_length=50)
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None


class StandardOut(StandardCreate, Out):
    id: int


class CriterionCreate(BaseModel):
    standard_id: int
    code: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    weight: Decimal | None = Field(None, ge=0, max_digits=5, decimal_places=2)


class CriterionUpdate(BaseModel):
    code: str | None = Field(None, min_length=1, max_length=50)
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    weight: Decimal | None = Field(None, ge=0, max_digits=5, decimal_places=2)


class CriterionOut(CriterionCreate, Out):
    id: int


class KpiCreate(BaseModel):
    criteria_id: int
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    formula: str | None = None
    unit: str | None = Field(None, max_length=50)
    target_value: Decimal | None = Field(None, max_digits=12, decimal_places=2)
    measurement_frequency: str | None = Field(None, max_length=50)


class KpiUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    description: str | None = None
    formula: str | None = None
    unit: str | None = Field(None, max_length=50)
    target_value: Decimal | None = Field(None, max_digits=12, decimal_places=2)
    measurement_frequency: str | None = Field(None, max_length=50)


class KpiOut(KpiCreate, Out):
    id: int


router.include_router(make_crud_router(
    prefix="/quality/frameworks", tag="quality", model=QualityFrameworks, entity="quality_framework",
    create_schema=FrameworkCreate, update_schema=FrameworkUpdate, out_schema=FrameworkOut,
    filters=("university_id",), children=[(Standards, "framework_id"), (ComplianceCheckRuns, "framework_id")],
    writer_permission="framework.manage", scope_filter=_framework_scope, validate_create=_validate_framework_create))

router.include_router(make_crud_router(
    prefix="/quality/standards", tag="quality", model=Standards, entity="quality_standard",
    create_schema=StandardCreate, update_schema=StandardUpdate, out_schema=StandardOut,
    filters=("framework_id",), children=[(Criteria, "standard_id"), (ComplianceCheckRuns, "standard_id")],
    writer_permission="framework.manage", scope_filter=_standard_scope, validate_create=_validate_standard_create))

router.include_router(make_crud_router(
    prefix="/quality/criteria", tag="quality", model=Criteria, entity="quality_criterion",
    create_schema=CriterionCreate, update_schema=CriterionUpdate, out_schema=CriterionOut,
    filters=("standard_id",), children=[(Kpis, "criteria_id"), (QualityAssessments, "criteria_id"),
              (Evidence, "criteria_id"), (EvidenceRequirements, "criteria_id"),
              (ComplianceCheckRuns, "criteria_id"), (SurveyTemplateQuestions, "criteria_id"),
              (SurveyQuestions, "criteria_id")],
    writer_permission="framework.manage", scope_filter=_criterion_scope, validate_create=_validate_criterion_create))

router.include_router(make_crud_router(
    prefix="/quality/kpis", tag="quality", model=Kpis, entity="quality_kpi",
    create_schema=KpiCreate, update_schema=KpiUpdate, out_schema=KpiOut,
    filters=("criteria_id",),
    children=[(Evidence, "kpi_id"), (EvidenceRequirements, "kpi_id"),
              (ComplianceCheckRuns, "kpi_id"), (KpiValues, "kpi_id"),
              (SurveyTemplateQuestions, "kpi_id"), (SurveyQuestions, "kpi_id")],
    writer_permission="framework.manage", scope_filter=_kpi_scope, validate_create=_validate_kpi_create))


# Bulk import for criteria (quality-standard elements). This is intentionally
# separate from /import, which handles academic structure and student data.
CRITERIA_IMPORT_MAX_BYTES = 5 * 1024 * 1024
CRITERIA_HEADERS = {
    "code": {"code", "الكود", "كود العنصر"},
    "name": {"name", "اسم العنصر", "الاسم", "الاسم العربي"},
    "description": {"description", "description (original nars)", "الوصف", "وصف العنصر", "الوصف الأصلي (english)"},
    "weight": {"weight", "الوزن", "وزن العنصر"},
}


def _criteria_standard_for_user(db: Session, standard_id: int, user: Users):
    university_id = _quality_university_id(db, user)
    standard = db.execute(
        select(Standards).join(QualityFrameworks, Standards.framework_id == QualityFrameworks.id)
        .where(Standards.id == standard_id, QualityFrameworks.university_id == university_id)
    ).scalar_one_or_none()
    if standard is None:
        raise HTTPException(404, "standard_not_found")
    return standard


def _criteria_import_rows(data: bytes, standard_id: int, db: Session):
    try:
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
        sheet = workbook.active
        raw_headers = [str(v or "").strip().lower() for v in next(sheet.iter_rows(min_row=1, max_row=1, values_only=True))]
    except Exception as exc:
        raise HTTPException(422, "invalid_xlsx") from exc

    header_indexes = {}
    for key, aliases in CRITERIA_HEADERS.items():
        found = next((i for i, value in enumerate(raw_headers) if value in aliases), None)
        if found is not None:
            header_indexes[key] = found
    if "code" not in header_indexes or "name" not in header_indexes:
        workbook.close()
        raise HTTPException(422, "missing_required_columns_code_name")

    existing_codes = {c.code.casefold() for c in db.scalars(select(Criteria).where(Criteria.standard_id == standard_id)).all()}
    seen_codes = set()
    rows, errors = [], []
    for row_number, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if not any(v is not None and str(v).strip() for v in values):
            continue
        def cell(key):
            index = header_indexes.get(key)
            return values[index] if index is not None and index < len(values) else None
        code = str(cell("code") or "").strip()
        name = str(cell("name") or "").strip()
        description_value = cell("description")
        description = str(description_value).strip() if description_value is not None and str(description_value).strip() else None
        weight_value = cell("weight")
        weight = None
        row_errors = []
        if not code:
            row_errors.append("الكود مطلوب")
        elif len(code) > 50:
            row_errors.append("الكود يتجاوز 50 حرفًا")
        if not name:
            row_errors.append("اسم العنصر مطلوب")
        elif len(name) > 200:
            row_errors.append("اسم العنصر يتجاوز 200 حرف")
        if code:
            folded = code.casefold()
            if folded in seen_codes:
                row_errors.append("الكود مكرر داخل الملف")
            elif folded in existing_codes:
                row_errors.append("الكود موجود بالفعل في هذا المعيار")
            seen_codes.add(folded)
        if weight_value is not None and str(weight_value).strip() != "":
            try:
                weight = Decimal(str(weight_value).strip())
                if not weight.is_finite() or weight < 0 or weight > Decimal("999.99") or weight.as_tuple().exponent < -2:
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                row_errors.append("الوزن يجب أن يكون رقمًا من 0 إلى 999.99 وبحد أقصى منزلتين عشريتين")
        if row_errors:
            errors.append({"row": row_number, "code": code, "errors": row_errors})
        rows.append({"row": row_number, "code": code, "name": name, "description": description,
                     "weight": str(weight) if weight is not None else None})
    workbook.close()
    if not rows:
        errors.append({"row": 0, "code": "", "errors": ["الملف لا يحتوي على عناصر للاستيراد"]})
    return rows, errors


@router.get("/quality/criteria/import-template")
def criteria_import_template(standard_id: int, db: Session = Depends(get_db),
                             user: Users = Depends(require_permission("framework.manage"))):
    standard = _criteria_standard_for_user(db, standard_id, user)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "عناصر المعيار"
    sheet.append(["Code", "Name", "Description", "Weight"])
    sheet.freeze_panes = "A2"
    for column, width in {"A": 24, "B": 38, "C": 60, "D": 14}.items():
        sheet.column_dimensions[column].width = width
    output = BytesIO()
    workbook.save(output)
    filename = f"criteria_import_template_{standard.code}.xlsx"
    return Response(output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


async def _read_criteria_file(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "xlsx_only")
    data = await file.read()
    if len(data) > CRITERIA_IMPORT_MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    return data


@router.post("/quality/criteria/import-preview")
async def preview_criteria_import(standard_id: int = Form(...), file: UploadFile = File(...),
                                  db: Session = Depends(get_db),
                                  user: Users = Depends(require_permission("framework.manage"))):
    _criteria_standard_for_user(db, standard_id, user)
    rows, errors = _criteria_import_rows(await _read_criteria_file(file), standard_id, db)
    invalid_row_numbers = {e["row"] for e in errors if e["row"]}
    return {"standard_id": standard_id, "total": len(rows), "valid": len(rows) - len(invalid_row_numbers),
            "can_commit": not errors and bool(rows), "rows": rows, "errors": errors}


@router.post("/quality/criteria/import-commit")
async def commit_criteria_import(standard_id: int = Form(...), file: UploadFile = File(...),
                                 db: Session = Depends(get_db),
                                 user: Users = Depends(require_permission("framework.manage"))):
    _criteria_standard_for_user(db, standard_id, user)
    rows, errors = _criteria_import_rows(await _read_criteria_file(file), standard_id, db)
    if errors or not rows:
        return {"committed": False, "total": len(rows), "created": 0, "errors": errors,
                "message": "لم يتم حفظ أي عنصر لوجود أخطاء. صحح الملف ثم أعد المعاينة."}
    try:
        db.add_all([Criteria(standard_id=standard_id, code=row["code"], name=row["name"],
                            description=row["description"], weight=Decimal(row["weight"]) if row["weight"] is not None else None)
                     for row in rows])
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, "criteria_import_conflict_retry_preview")
    return {"committed": True, "total": len(rows), "created": len(rows), "errors": [],
            "message": "تم استيراد عناصر المعيار بنجاح."}


# Bulk KPI import. Criteria are resolved by their stable codes, not database IDs.
KPI_IMPORT_MAX_BYTES = 5 * 1024 * 1024
KPI_IMPORT_HEADERS = {
    "criteria_code": {"criteria_code", "criterion_code", "كود العنصر", "كود المعيار"},
    "name": {"name", "اسم المؤشر", "اسم مؤشر الأداء"},
    "description": {"description", "الوصف"},
    "formula": {"formula", "معادلة الحساب", "المعادلة"},
    "unit": {"unit", "وحدة القياس"},
    "target_value": {"target_value", "target", "القيمة المستهدفة", "المستهدف"},
    "measurement_frequency": {"measurement_frequency", "frequency", "دورية القياس", "الدورية"},
}


def _kpi_import_rows(data: bytes, standard_id: int, db: Session):
    try:
        workbook = load_workbook(BytesIO(data), read_only=True, data_only=True)
        sheet = workbook["KPIs"] if "KPIs" in workbook.sheetnames else workbook.active
        iterator = sheet.iter_rows(min_row=1, max_row=1, values_only=True)
        raw_headers = [str(v or "").strip().lower() for v in next(iterator)]
    except Exception as exc:
        raise HTTPException(422, "invalid_xlsx") from exc

    header_indexes = {}
    for key, aliases in KPI_IMPORT_HEADERS.items():
        found = next((i for i, value in enumerate(raw_headers) if value in aliases), None)
        if found is not None:
            header_indexes[key] = found
    if "criteria_code" not in header_indexes or "name" not in header_indexes:
        workbook.close()
        raise HTTPException(422, "missing_required_columns_criteria_code_name")

    criteria = db.scalars(select(Criteria).where(Criteria.standard_id == standard_id)).all()
    criteria_by_code = {c.code.casefold(): c for c in criteria}
    existing_kpis = db.execute(
        select(Kpis.criteria_id, Kpis.name).join(Criteria, Kpis.criteria_id == Criteria.id)
        .where(Criteria.standard_id == standard_id)
    ).all()
    existing_names = {(criterion_id, name.strip().casefold()) for criterion_id, name in existing_kpis}
    seen_names = set()
    rows, errors = [], []

    for row_number, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if not any(v is not None and str(v).strip() for v in values):
            continue

        def cell(key):
            index = header_indexes.get(key)
            return values[index] if index is not None and index < len(values) else None

        criteria_code = str(cell("criteria_code") or "").strip()
        name = str(cell("name") or "").strip()
        criterion = criteria_by_code.get(criteria_code.casefold())
        description = str(cell("description")).strip() if cell("description") is not None and str(cell("description")).strip() else None
        formula = str(cell("formula")).strip() if cell("formula") is not None and str(cell("formula")).strip() else None
        unit = str(cell("unit")).strip() if cell("unit") is not None and str(cell("unit")).strip() else None
        frequency = str(cell("measurement_frequency")).strip() if cell("measurement_frequency") is not None and str(cell("measurement_frequency")).strip() else None
        target_raw = cell("target_value")
        target = None
        row_errors = []

        if not criteria_code:
            row_errors.append("كود عنصر المعيار مطلوب")
        elif criterion is None:
            row_errors.append("كود العنصر غير موجود ضمن المعيار المحدد")
        if not name:
            row_errors.append("اسم المؤشر مطلوب")
        elif len(name) > 200:
            row_errors.append("اسم المؤشر يتجاوز 200 حرف")
        if unit and len(unit) > 50:
            row_errors.append("وحدة القياس تتجاوز 50 حرفًا")
        if frequency and len(frequency) > 50:
            row_errors.append("دورية القياس تتجاوز 50 حرفًا")
        if target_raw is not None and str(target_raw).strip() != "":
            try:
                target = Decimal(str(target_raw).strip())
                if (not target.is_finite()
                        or target.copy_abs() > Decimal("9999999999.99")
                        or target.as_tuple().exponent < -2):
                    raise InvalidOperation
            except (InvalidOperation, ValueError):
                row_errors.append("القيمة المستهدفة يجب أن تكون رقمًا بحد أقصى منزلتين عشريتين و12 رقمًا")

        if criterion is not None and name:
            duplicate_key = (criterion.id, name.casefold())
            if duplicate_key in seen_names:
                row_errors.append("اسم المؤشر مكرر لنفس العنصر داخل الملف")
            elif duplicate_key in existing_names:
                row_errors.append("يوجد بالفعل مؤشر بهذا الاسم لنفس العنصر")
            seen_names.add(duplicate_key)

        if row_errors:
            errors.append({"row": row_number, "criteria_code": criteria_code, "name": name, "errors": row_errors})
        rows.append({
            "row": row_number, "criteria_code": criteria_code,
            "criteria_name": criterion.name if criterion else None,
            "name": name, "description": description, "formula": formula,
            "unit": unit, "target_value": str(target) if target is not None else None,
            "measurement_frequency": frequency,
            "criteria_id": criterion.id if criterion else None,
        })

    workbook.close()
    if not rows:
        errors.append({"row": 0, "criteria_code": "", "name": "", "errors": ["الملف لا يحتوي على مؤشرات للاستيراد"]})
    return rows, errors


async def _read_kpi_file(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(422, "xlsx_only")
    data = await file.read()
    if len(data) > KPI_IMPORT_MAX_BYTES:
        raise HTTPException(413, "file_too_large")
    return data


@router.get("/quality/kpis/import-template")
def kpi_import_template(standard_id: int, db: Session = Depends(get_db),
                        user: Users = Depends(require_permission("framework.manage"))):
    standard = _criteria_standard_for_user(db, standard_id, user)
    criteria = db.scalars(select(Criteria).where(Criteria.standard_id == standard_id).order_by(Criteria.code)).all()
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "KPIs"
    sheet.append(["Criteria_Code", "Name", "Description", "Formula", "Unit", "Target_Value", "Measurement_Frequency"])
    sheet.freeze_panes = "A2"
    for column, width in {"A": 28, "B": 34, "C": 48, "D": 42, "E": 18, "F": 18, "G": 24}.items():
        sheet.column_dimensions[column].width = width
    reference = workbook.create_sheet("Criteria Reference")
    reference.append(["Criteria_Code", "Criteria_Name"])
    for criterion in criteria:
        reference.append([criterion.code, criterion.name])
    reference.freeze_panes = "A2"
    reference.column_dimensions["A"].width = 30
    reference.column_dimensions["B"].width = 60
    output = BytesIO()
    workbook.save(output)
    filename = f"kpi_import_template_{standard.code}.xlsx"
    return Response(output.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.post("/quality/kpis/import-preview")
async def preview_kpi_import(standard_id: int = Form(...), file: UploadFile = File(...),
                             db: Session = Depends(get_db),
                             user: Users = Depends(require_permission("framework.manage"))):
    _criteria_standard_for_user(db, standard_id, user)
    rows, errors = _kpi_import_rows(await _read_kpi_file(file), standard_id, db)
    invalid_row_numbers = {e["row"] for e in errors if e["row"]}
    return {"standard_id": standard_id, "total": len(rows), "valid": len(rows) - len(invalid_row_numbers),
            "can_commit": not errors and bool(rows), "rows": rows, "errors": errors}


@router.post("/quality/kpis/import-commit")
async def commit_kpi_import(standard_id: int = Form(...), file: UploadFile = File(...),
                            db: Session = Depends(get_db),
                            user: Users = Depends(require_permission("framework.manage"))):
    _criteria_standard_for_user(db, standard_id, user)
    rows, errors = _kpi_import_rows(await _read_kpi_file(file), standard_id, db)
    if errors or not rows:
        return {"committed": False, "total": len(rows), "created": 0, "errors": errors,
                "message": "لم يتم حفظ أي مؤشر لوجود أخطاء. صحح الملف ثم أعد المعاينة."}
    try:
        db.add_all([
            Kpis(criteria_id=row["criteria_id"], name=row["name"], description=row["description"],
                 formula=row["formula"], unit=row["unit"],
                 target_value=Decimal(row["target_value"]) if row["target_value"] is not None else None,
                 measurement_frequency=row["measurement_frequency"])
            for row in rows
        ])
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(409, "kpi_import_conflict_retry_preview")
    return {"committed": True, "total": len(rows), "created": len(rows), "errors": [],
            "message": "تم استيراد مؤشرات الأداء بنجاح."}
