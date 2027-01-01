from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import Permissions, RolePermissions, Roles, UserRoles, Users
from app.services.user_management import get_active_quality_officer_scopes

SCOPE_FIELD = {"faculty": "faculty_id", "department": "department_id", "program": "program_id"}


class UserServiceError(Exception):
    def __init__(self, code: str, message: str):
        self.code, self.message = code, message
        super().__init__(message)


def get_user_by_email(db: Session, email: str) -> Users | None:
    return db.scalars(select(Users).where(func.lower(Users.email) == email.strip().lower())).first()


def get_system_role(db: Session, code: str) -> Roles | None:
    return db.scalars(select(Roles).where(Roles.code == code, Roles.university_id.is_(None))).first()


def get_permission_codes(db: Session, user_id: int) -> set[str]:
    codes = set(db.scalars(
        select(Permissions.code)
        .join(RolePermissions, RolePermissions.permission_id == Permissions.id)
        .join(UserRoles, UserRoles.role_id == RolePermissions.role_id)
        .where(UserRoles.user_id == user_id)
        .distinct()
    ))
    if get_active_quality_officer_scopes(db, user_id):
        codes.add("user.manage")
    return codes


def get_user_roles(db: Session, user_id: int) -> list[dict]:
    rows = db.execute(
        select(Roles, UserRoles)
        .join(UserRoles, UserRoles.role_id == Roles.id)
        .where(UserRoles.user_id == user_id)
        .order_by(UserRoles.id)
    ).all()
    return [
        {
            "code": role.code,
            "name": role.name,
            "scope_level": role.scope_level,
            "university_id": assignment.university_id,
            "faculty_id": assignment.faculty_id,
            "department_id": assignment.department_id,
            "program_id": assignment.program_id,
        }
        for role, assignment in rows
    ]


def create_user(
    db: Session, *, email: str, password: str, first_name: str, last_name: str,
    role_code: str, university_id: int, faculty_id: int | None = None,
    department_id: int | None = None, program_id: int | None = None,
    phone: str | None = None, assigned_by: int | None = None,
) -> Users:
    """Legacy internal helper retained for controlled bootstrap and test fixtures."""
    if get_user_by_email(db, email):
        raise UserServiceError("email_taken", "email already registered")
    role = get_system_role(db, role_code)
    if role is None:
        raise UserServiceError("unknown_role", f"unknown role '{role_code}'")
    scope = {"faculty_id": faculty_id, "department_id": department_id, "program_id": program_id}
    needed = SCOPE_FIELD.get(role.scope_level)
    if needed and scope[needed] is None:
        raise UserServiceError("scope_required", f"role '{role_code}' needs {needed}")
    user = Users(
        email=email.strip(), password_hash=hash_password(password),
        first_name=first_name.strip(), last_name=last_name.strip(), phone=phone,
        is_active=True, is_verified=True,
    )
    db.add(user)
    db.flush()
    db.add(UserRoles(
        user_id=user.id, role_id=role.id, university_id=university_id,
        assigned_by=assigned_by, **scope,
    ))
    db.commit()
    return user



def get_single_user_university_id(db: Session, user_id: int) -> int | None:
    """Return a university only when every role assignment has the same non-null university."""
    university_ids = set(db.scalars(
        select(UserRoles.university_id).where(UserRoles.user_id == user_id)
    ).all())
    if not university_ids or None in university_ids or len(university_ids) != 1:
        return None
    return next(iter(university_ids))
