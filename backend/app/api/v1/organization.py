import datetime as dt

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update

from app.api.v1.crud import make_crud_router
from app.models import (AcademicRecords, AcademicYears, Courses, CourseSections, Departments,
                        FacultyMembers, Faculties, Programs, Semesters, Students, Universities)
from app.services.users import get_single_user_university_id

router = APIRouter()

def _university_id(db, user) -> int:
    university_id = get_single_user_university_id(db, user.id)
    if university_id is None:
        from fastapi import HTTPException
        raise HTTPException(403, "ambiguous_university")
    return university_id


def _faculty_scope(db, user):
    return Faculties.university_id == _university_id(db, user)


def _department_scope(db, user):
    return Departments.faculty_id.in_(
        select(Faculties.id).where(Faculties.university_id == _university_id(db, user))
    )


def _program_scope(db, user):
    return Programs.department_id.in_(
        select(Departments.id).join(Faculties, Faculties.id == Departments.faculty_id)
        .where(Faculties.university_id == _university_id(db, user))
    )


def _year_scope(db, user):
    return AcademicYears.university_id == _university_id(db, user)


def _semester_scope(db, user):
    return Semesters.academic_year_id.in_(
        select(AcademicYears.id).where(AcademicYears.university_id == _university_id(db, user))
    )


def _validate_faculty_create(db, data, user):
    from fastapi import HTTPException
    if db.get(Universities, data.university_id) is None:
        raise HTTPException(422, "invalid_reference")
    if data.university_id != _university_id(db, user):
        raise HTTPException(404, "not_found")


def _validate_department_create(db, data, user):
    from fastapi import HTTPException
    parent = db.get(Faculties, data.faculty_id)
    if parent is None:
        raise HTTPException(422, "invalid_reference")
    if parent.university_id != _university_id(db, user):
        raise HTTPException(404, "not_found")


def _validate_program_create(db, data, user):
    from fastapi import HTTPException
    parent = db.get(Departments, data.department_id)
    if parent is None:
        raise HTTPException(422, "invalid_reference")
    if db.scalar(select(Faculties.id).where(
        Faculties.id == parent.faculty_id, _faculty_scope(db, user)
    )) is None:
        raise HTTPException(404, "not_found")


def _validate_year_create(db, data, user):
    from fastapi import HTTPException
    if db.get(Universities, data.university_id) is None:
        raise HTTPException(422, "invalid_reference")
    if data.university_id != _university_id(db, user):
        raise HTTPException(404, "not_found")


def _validate_semester_create(db, data, user):
    from fastapi import HTTPException
    parent = db.get(AcademicYears, data.academic_year_id)
    if parent is None:
        raise HTTPException(422, "invalid_reference")
    if parent.university_id != _university_id(db, user):
        raise HTTPException(404, "not_found")

Name = Field(min_length=1, max_length=200)
Code = Field(min_length=1, max_length=50)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------- faculties ----------------
class FacultyCreate(BaseModel):
    university_id: int
    name: str = Name
    code: str = Code
    description: str | None = None


class FacultyUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    code: str | None = Field(None, min_length=1, max_length=50)
    description: str | None = None


class FacultyOut(FacultyCreate, Out):
    id: int


# ---------------- departments ----------------
class DepartmentCreate(BaseModel):
    faculty_id: int
    name: str = Name
    code: str = Code
    description: str | None = None


class DepartmentUpdate(FacultyUpdate):
    pass


class DepartmentOut(DepartmentCreate, Out):
    id: int


# ---------------- programs ----------------
class ProgramCreate(BaseModel):
    department_id: int
    name: str = Name
    code: str = Code
    degree_type: str | None = Field(None, max_length=50)
    duration_years: int | None = Field(None, gt=0, le=15)


class ProgramUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    code: str | None = Field(None, min_length=1, max_length=50)
    degree_type: str | None = Field(None, max_length=50)
    duration_years: int | None = Field(None, gt=0, le=15)


class ProgramOut(ProgramCreate, Out):
    id: int


# ---------------- academic years ----------------
class YearCreate(BaseModel):
    university_id: int
    name: str = Field(min_length=1, max_length=50)
    start_date: dt.date
    end_date: dt.date
    is_current: bool = False

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class YearUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=50)
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    is_current: bool | None = None


class YearOut(Out):
    id: int
    university_id: int
    name: str
    start_date: dt.date
    end_date: dt.date
    is_current: bool


def _only_one_current_year(db, year):
    """Marking a year as current un-marks the other years of the same university."""
    if year.is_current:
        db.execute(update(AcademicYears)
                   .where(AcademicYears.university_id == year.university_id,
                          AcademicYears.id != (year.id or 0))
                   .values(is_current=False))


# ---------------- semesters ----------------
class SemesterCreate(BaseModel):
    academic_year_id: int
    name: str = Field(min_length=1, max_length=50)
    start_date: dt.date
    end_date: dt.date

    @model_validator(mode="after")
    def _dates(self):
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class SemesterUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=50)
    start_date: dt.date | None = None
    end_date: dt.date | None = None


class SemesterOut(SemesterCreate, Out):
    id: int


router.include_router(make_crud_router(
    prefix="/faculties", tag="organization", model=Faculties, entity="faculty",
    create_schema=FacultyCreate, update_schema=FacultyUpdate, out_schema=FacultyOut,
    filters=("university_id",), children=[(Departments, "faculty_id")],
    scope_filter=_faculty_scope, validate_create=_validate_faculty_create))

router.include_router(make_crud_router(
    prefix="/departments", tag="organization", model=Departments, entity="department",
    create_schema=DepartmentCreate, update_schema=DepartmentUpdate, out_schema=DepartmentOut,
    filters=("faculty_id",), scope_filter=_department_scope, validate_create=_validate_department_create,
    children=[(Programs, "department_id"), (Courses, "department_id"), (FacultyMembers, "department_id")]))

router.include_router(make_crud_router(
    prefix="/programs", tag="organization", model=Programs, entity="program",
    create_schema=ProgramCreate, update_schema=ProgramUpdate, out_schema=ProgramOut,
    filters=("department_id",), children=[(Students, "program_id")],
    scope_filter=_program_scope, validate_create=_validate_program_create))

router.include_router(make_crud_router(
    prefix="/academic-years", tag="calendar", model=AcademicYears, entity="academic_year",
    create_schema=YearCreate, update_schema=YearUpdate, out_schema=YearOut,
    filters=("university_id",), children=[(Semesters, "academic_year_id")],
    pre_save=_only_one_current_year, scope_filter=_year_scope, validate_create=_validate_year_create))

router.include_router(make_crud_router(
    prefix="/semesters", tag="calendar", model=Semesters, entity="semester",
    create_schema=SemesterCreate, update_schema=SemesterUpdate, out_schema=SemesterOut,
    filters=("academic_year_id",), scope_filter=_semester_scope, validate_create=_validate_semester_create,
    children=[(CourseSections, "semester_id"), (AcademicRecords, "semester_id")]))
