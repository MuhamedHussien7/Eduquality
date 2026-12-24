
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Faculties,
    Roles,
    UserManagementDelegations,
    UserRoles,
    Users,
)


class UserManagementAccessError(Exception):
    pass


def get_active_quality_officer_scopes(
    db: Session,
    user_id: int,
) -> list[dict]:
    rows = db.execute(
        select(
            UserRoles.id,
            UserRoles.university_id,
            UserRoles.faculty_id,
        )
        .join(
            UserManagementDelegations,
            UserManagementDelegations.user_role_id == UserRoles.id,
        )
        .join(Roles, Roles.id == UserRoles.role_id)
        .join(Faculties, Faculties.id == UserRoles.faculty_id)
        .join(Users, Users.id == UserRoles.user_id)
        .where(
            UserRoles.user_id == user_id,
            Roles.code == "quality_officer",
            Roles.scope_level == "faculty",
            Roles.university_id.is_(None),
            UserRoles.faculty_id.is_not(None),
            Faculties.university_id == UserRoles.university_id,
            UserManagementDelegations.is_active.is_(True),
            UserManagementDelegations.revoked_at.is_(None),
            Users.is_active.is_(True),
        )
        .order_by(UserRoles.id)
    ).all()

    return [
        {
            "user_role_id": row.id,
            "university_id": row.university_id,
            "faculty_id": row.faculty_id,
        }
        for row in rows
    ]


def is_super_admin(db: Session, user_id: int) -> bool:
    return db.execute(
        select(UserRoles.id)
        .join(Roles, Roles.id == UserRoles.role_id)
        .join(Users, Users.id == UserRoles.user_id)
        .where(
            UserRoles.user_id == user_id,
            Roles.code == "super_admin",
            Roles.university_id.is_(None),
            Users.is_active.is_(True),
        )
        .limit(1)
    ).first() is not None



def get_user_management_context(
    db: Session,
    user_id: int,
) -> dict:
    if is_super_admin(db, user_id):
        return {
            "is_super_admin": True,
            "university_ids": None,
            "faculty_ids_by_university": None,
            "scopes": [],
        }

    scopes = get_active_quality_officer_scopes(db, user_id)

    if not scopes:
        raise UserManagementAccessError(
            "user_management_access_denied"
        )

    faculty_ids_by_university = {}

    for scope in scopes:
        university_id = scope["university_id"]
        faculty_id = scope["faculty_id"]

        faculty_ids_by_university.setdefault(
            university_id, set()
        ).add(faculty_id)

    return {
        "is_super_admin": False,
        "university_ids": sorted(faculty_ids_by_university),
        "faculty_ids_by_university": {
            university_id: sorted(faculty_ids)
            for university_id, faculty_ids
            in faculty_ids_by_university.items()
        },
        "scopes": scopes,
    }
