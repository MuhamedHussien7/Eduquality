from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_permission
from app.core.database import get_db
from app.core.security import MAX_PASSWORD_BYTES
from app.models import Roles, Users
from app.services.users import UserServiceError, create_user, get_user_roles

router = APIRouter(tags=["users"])


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=MAX_PASSWORD_BYTES)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = None
    role_code: str
    university_id: int
    faculty_id: int | None = None
    department_id: int | None = None
    program_id: int | None = None


class UserOut(BaseModel):
    id: int
    email: str
    first_name: str
    last_name: str
    is_active: bool
    role_codes: list[str]


class RoleListOut(BaseModel):
    code: str
    name: str
    scope_level: str
    description: str | None = None


def _user_out(db: Session, u: Users) -> UserOut:
    return UserOut(id=u.id, email=u.email, first_name=u.first_name, last_name=u.last_name,
                   is_active=u.is_active, role_codes=[r["code"] for r in get_user_roles(db, u.id)])


@router.get("/roles", response_model=list[RoleListOut])
def list_roles(db: Session = Depends(get_db), _=Depends(require_permission("user.manage"))):
    return db.scalars(select(Roles).where(Roles.university_id.is_(None)).order_by(Roles.id)).all()


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _=Depends(require_permission("user.manage"))):
    users = db.scalars(select(Users).order_by(Users.id)).all()
    return [_user_out(db, u) for u in users]


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user_endpoint(
    data: UserCreate,
    db: Session = Depends(get_db),
    admin: Users = Depends(require_permission("user.manage")),
):
    try:
        user = create_user(db, assigned_by=admin.id, **data.model_dump())
    except UserServiceError as e:
        code = status.HTTP_409_CONFLICT if e.code == "email_taken" else 422
        raise HTTPException(code, e.code)
    return _user_out(db, user)
