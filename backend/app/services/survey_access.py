"""Role-scope helpers for survey visibility and schedule operations.

A university boundary is necessary but not sufficient: each role must also stay
within its assigned faculty, department, or teaching assignments.
"""
from sqlalchemy import and_, false, or_, select, true
from sqlalchemy.orm import Session

from app.models import (
    Courses, CourseSections, Departments, Faculties, FacultyMembers,
    InstructorAssignments, Permissions, Programs, RolePermissions, Roles,
    UserRoles, Surveys,
)
from app.services.users import get_single_user_university_id


def get_user_academic_scope(db: Session, user_id: int, permission_codes: set[str]) -> dict | None:
    """Return the academic scope of role assignments that grant these permissions.

    None means the user's university context is absent or ambiguous. A scope
    with no allowed IDs is intentionally deny-all.
    """
    university_id = get_single_user_university_id(db, user_id)
    if university_id is None:
        return None

    assignments = db.execute(
        select(Roles.scope_level, UserRoles.faculty_id, UserRoles.department_id)
        .join(UserRoles, UserRoles.role_id == Roles.id)
        .join(RolePermissions, RolePermissions.role_id == Roles.id)
        .join(Permissions, Permissions.id == RolePermissions.permission_id)
        .where(
            UserRoles.user_id == user_id,
            UserRoles.university_id == university_id,
            Permissions.code.in_(permission_codes),
        )
        .distinct()
    ).all()

    all_university = any(level == "university" for level, _, _ in assignments)
    faculty_ids = {faculty_id for level, faculty_id, _ in assignments
                   if level == "faculty" and faculty_id is not None}
    department_ids = {department_id for level, _, department_id in assignments
                      if level == "department" and department_id is not None}

    if all_university:
        return {
            "university_id": university_id, "all": True,
            "faculty_ids": set(), "department_ids": set(), "course_section_ids": set(),
        }

    if faculty_ids:
        department_ids.update(db.scalars(
            select(Departments.id)
            .join(Faculties, Faculties.id == Departments.faculty_id)
            .where(Faculties.university_id == university_id, Faculties.id.in_(faculty_ids))
        ).all())

    department_ids = set(db.scalars(
        select(Departments.id)
        .join(Faculties, Faculties.id == Departments.faculty_id)
        .where(
            Faculties.university_id == university_id,
            Departments.id.in_(department_ids),
        )
    ).all()) if department_ids else set()

    has_course_role = any(level == "course" for level, _, _ in assignments)
    course_section_ids = set()
    if has_course_role:
        course_section_ids = set(db.scalars(
            select(InstructorAssignments.course_section_id)
            .join(FacultyMembers, FacultyMembers.id == InstructorAssignments.faculty_member_id)
            .join(CourseSections, CourseSections.id == InstructorAssignments.course_section_id)
            .join(Courses, Courses.id == CourseSections.course_id)
            .where(
                FacultyMembers.user_id == user_id,
                FacultyMembers.university_id == university_id,
                Courses.university_id == university_id,
            )
        ).all())

    return {
        "university_id": university_id, "all": False,
        "faculty_ids": faculty_ids, "department_ids": department_ids,
        "course_section_ids": course_section_ids,
    }


def survey_scope_clause(scope: dict):
    if scope["all"]:
        return true()

    conditions = []
    department_ids = scope["department_ids"]
    if department_ids:
        section_ids = select(CourseSections.id).join(
            Courses, Courses.id == CourseSections.course_id
        ).where(
            Courses.university_id == scope["university_id"],
            Courses.department_id.in_(department_ids),
        )
        program_ids = select(Programs.id).join(
            Departments, Departments.id == Programs.department_id
        ).join(Faculties, Faculties.id == Departments.faculty_id).where(
            Faculties.university_id == scope["university_id"],
            Departments.id.in_(department_ids),
        )
        conditions.extend([
            Surveys.course_section_id.in_(section_ids),
            Surveys.program_id.in_(program_ids),
        ])

    if scope["course_section_ids"]:
        conditions.append(Surveys.course_section_id.in_(scope["course_section_ids"]))

    return or_(*conditions) if conditions else false()


def course_scope_clause(scope: dict):
    if scope["all"]:
        return true()

    conditions = []
    if scope["department_ids"]:
        conditions.append(and_(
            Courses.university_id == scope["university_id"],
            Courses.department_id.in_(scope["department_ids"]),
        ))
    if scope["course_section_ids"]:
        conditions.append(and_(
            Courses.university_id == scope["university_id"],
            Courses.id.in_(
                select(CourseSections.course_id).where(
                    CourseSections.id.in_(scope["course_section_ids"])
                )
            ),
        ))
    return or_(*conditions) if conditions else false()


def schedule_scope_allows(db: Session, scope: dict, program_id: int | None,
                          department_id: int | None) -> bool:
    if scope["all"]:
        return True
    if program_id is None and department_id is None:
        return False

    if program_id is not None:
        program_department_id = db.scalar(
            select(Programs.department_id).where(Programs.id == program_id)
        )
        if program_department_id is None or program_department_id not in scope["department_ids"]:
            return False

    if department_id is not None and department_id not in scope["department_ids"]:
        return False

    if program_id is not None and department_id is not None:
        return program_department_id == department_id
    return True


# Backwards-compatible name for the survey endpoints.
get_user_survey_scope = get_user_academic_scope
