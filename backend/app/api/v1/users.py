from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user_management_access
from app.core.database import get_db
from app.core.security import MAX_PASSWORD_BYTES
from app.models import Departments, Faculties, Programs, Roles, UserInvitations, Universities, Users
from app.services.account_management import (
    AccountManagementError, accept_user_invitation, cancel_user_invitation,
    change_user_role, create_invited_user, grant_user_management_delegation,
    list_managed_users, list_quality_officer_assignments,
    list_user_management_delegations, resend_user_invitation,
    revoke_user_management_delegation, set_user_active, update_basic_details,
)
from app.services.users import get_user_roles


router = APIRouter(tags=["users"])
MANAGEABLE_ROLE_CODES = {"student", "faculty_member", "dept_head"}


class InvitationCreate(BaseModel):
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    role_code: str
    university_id: int
    faculty_id: int | None = None
    department_id: int | None = None
    program_id: int | None = None
    student_code: str | None = Field(default=None, max_length=50)
    employee_code: str | None = Field(default=None, max_length=50)


class UserPatch(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=30)


class UserStatusPatch(BaseModel):
    is_active: bool


class UserRolePatch(BaseModel):
    role_code: str
    university_id: int
    faculty_id: int | None = None
    department_id: int | None = None
    program_id: int | None = None
    student_code: str | None = Field(default=None, max_length=50)
    employee_code: str | None = Field(default=None, max_length=50)


class InvitationAccept(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    password: str = Field(min_length=8, max_length=MAX_PASSWORD_BYTES)


class DelegationCreate(BaseModel):
    user_role_id: int


class UserOut(BaseModel):
    id: int
    email: str
    first_name: str
    last_name: str
    phone: str | None
    is_active: bool
    is_verified: bool
    role_codes: list[str]
    roles: list[dict]
    pending_invitation_id: int | None = None
    invitation_url: str | None = None


class RoleOut(BaseModel):
    code: str
    name: str
    scope_level: str
    description: str | None = None


class DelegationOut(BaseModel):
    id: int
    user_role_id: int
    granted_by: int
    is_active: bool
    created_at: datetime
    revoked_at: datetime | None = None
    user_id: int
    email: str
    name: str
    university_id: int
    faculty_id: int


def _raise(exc: AccountManagementError):
    raise HTTPException(exc.status_code, exc.code)


def _user_out(db: Session, user: Users) -> UserOut:
    roles = get_user_roles(db, user.id)
    pending = db.scalars(select(UserInvitations).where(
        UserInvitations.user_id == user.id,
        UserInvitations.accepted_at.is_(None),
        UserInvitations.revoked_at.is_(None),
        UserInvitations.expires_at > datetime.now(timezone.utc),
    ).order_by(UserInvitations.created_at.desc())).first()
    return UserOut(
        id=user.id, email=user.email, first_name=user.first_name, last_name=user.last_name,
        phone=user.phone, is_active=user.is_active, is_verified=user.is_verified,
        role_codes=[r["code"] for r in roles], roles=roles,
        pending_invitation_id=pending.id if pending else None,
    )


@router.get("/user-management/academic-options")
def academic_options(db: Session = Depends(get_db),
                     access: dict = Depends(require_user_management_access())):
    """Return only the academic hierarchy available to this account manager."""
    universities_stmt = select(Universities).order_by(Universities.name)
    faculties_stmt = select(Faculties).order_by(Faculties.name)
    departments_stmt = select(Departments).order_by(Departments.name)
    programs_stmt = select(Programs).order_by(Programs.name)

    if not access["is_super_admin"]:
        university_ids = access["university_ids"]
        faculty_ids = sorted({
            faculty_id
            for ids in access["faculty_ids_by_university"].values()
            for faculty_id in ids
        })
        universities_stmt = universities_stmt.where(Universities.id.in_(university_ids))
        faculties_stmt = faculties_stmt.where(Faculties.id.in_(faculty_ids))
        departments_stmt = departments_stmt.where(Departments.faculty_id.in_(faculty_ids))
        programs_stmt = programs_stmt.join(
            Departments, Departments.id == Programs.department_id
        ).where(Departments.faculty_id.in_(faculty_ids))

    return {
        "universities": [
            {"id": row.id, "name": row.name}
            for row in db.scalars(universities_stmt).all()
        ],
        "faculties": [
            {"id": row.id, "name": row.name, "university_id": row.university_id}
            for row in db.scalars(faculties_stmt).all()
        ],
        "departments": [
            {"id": row.id, "name": row.name, "faculty_id": row.faculty_id}
            for row in db.scalars(departments_stmt).all()
        ],
        "programs": [
            {"id": row.id, "name": row.name, "department_id": row.department_id}
            for row in db.scalars(programs_stmt).all()
        ],
    }


@router.get("/roles", response_model=list[RoleOut])
def list_roles(db: Session = Depends(get_db), access: dict = Depends(require_user_management_access())):
    stmt = select(Roles).where(Roles.university_id.is_(None))
    if not access["is_super_admin"]:
        stmt = stmt.where(Roles.code.in_(MANAGEABLE_ROLE_CODES))
    return db.scalars(stmt.order_by(Roles.id)).all()


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), access: dict = Depends(require_user_management_access())):
    return [_user_out(db, u) for u in list_managed_users(db, access)]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def invite_user(data: InvitationCreate, db: Session = Depends(get_db),
                access: dict = Depends(require_user_management_access())):
    try:
        user, invitation_url = create_invited_user(db, actor=access["user"], context=access, **data.model_dump())
    except AccountManagementError as exc:
        _raise(exc)
    return _user_out(db, user).model_copy(update={"invitation_url": invitation_url})


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, data: UserPatch, db: Session = Depends(get_db),
                access: dict = Depends(require_user_management_access())):
    try:
        user = update_basic_details(
            db, actor=access["user"], context=access, user_id=user_id,
            changes=data.model_dump(exclude_unset=True),
        )
    except AccountManagementError as exc:
        _raise(exc)
    return _user_out(db, user)


@router.patch("/users/{user_id}/status", response_model=UserOut)
def update_user_status(user_id: int, data: UserStatusPatch, db: Session = Depends(get_db),
                       access: dict = Depends(require_user_management_access())):
    try:
        user = set_user_active(
            db, actor=access["user"], context=access, user_id=user_id, is_active=data.is_active
        )
    except AccountManagementError as exc:
        _raise(exc)
    return _user_out(db, user)


@router.patch("/users/{user_id}/role", response_model=UserOut)
def update_user_role(user_id: int, data: UserRolePatch, db: Session = Depends(get_db),
                     access: dict = Depends(require_user_management_access())):
    try:
        user = change_user_role(
            db, actor=access["user"], context=access, user_id=user_id, **data.model_dump()
        )
    except AccountManagementError as exc:
        _raise(exc)
    return _user_out(db, user)


@router.post("/users/{user_id}/invitations/resend", status_code=status.HTTP_202_ACCEPTED)
def resend_invitation(user_id: int, db: Session = Depends(get_db),
                      access: dict = Depends(require_user_management_access())):
    try:
        invitation_url = resend_user_invitation(db, actor=access["user"], context=access, user_id=user_id)
    except AccountManagementError as exc:
        _raise(exc)
    return {"status": "invitation_resent", "invitation_url": invitation_url}


@router.delete("/users/{user_id}/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_invitation(user_id: int, invitation_id: int, db: Session = Depends(get_db),
                      access: dict = Depends(require_user_management_access())):
    try:
        cancel_user_invitation(
            db, actor=access["user"], context=access, user_id=user_id, invitation_id=invitation_id
        )
    except AccountManagementError as exc:
        _raise(exc)


@router.post("/users/invitations/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_invitation(data: InvitationAccept, db: Session = Depends(get_db)):
    try:
        accept_user_invitation(db, token=data.token, password=data.password)
    except AccountManagementError as exc:
        _raise(exc)


@router.get("/user-management/quality-officers")
def quality_officers(db: Session = Depends(get_db),
                     access: dict = Depends(require_user_management_access())):
    if not access["is_super_admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "super_admin_required")
    return list_quality_officer_assignments(db)


@router.get("/user-management/delegations", response_model=list[DelegationOut])
def delegations(db: Session = Depends(get_db),
                access: dict = Depends(require_user_management_access())):
    if not access["is_super_admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "super_admin_required")
    return list_user_management_delegations(db)


@router.post("/user-management/delegations", status_code=status.HTTP_201_CREATED)
def grant_delegation(data: DelegationCreate, db: Session = Depends(get_db),
                     access: dict = Depends(require_user_management_access())):
    if not access["is_super_admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "super_admin_required")
    try:
        row = grant_user_management_delegation(
            db, actor=access["user"], user_role_id=data.user_role_id
        )
    except AccountManagementError as exc:
        _raise(exc)
    return {"id": row.id, "user_role_id": row.user_role_id, "is_active": row.is_active}


@router.delete("/user-management/delegations/{delegation_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_delegation(delegation_id: int, db: Session = Depends(get_db),
                      access: dict = Depends(require_user_management_access())):
    if not access["is_super_admin"]:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "super_admin_required")
    try:
        revoke_user_management_delegation(db, actor=access["user"], delegation_id=delegation_id)
    except AccountManagementError as exc:
        _raise(exc)
