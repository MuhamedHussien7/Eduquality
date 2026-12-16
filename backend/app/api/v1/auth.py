from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.models import Users
from app.services.users import get_permission_codes, get_user_by_email, get_user_roles

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RoleOut(BaseModel):
    code: str
    name: str
    scope_level: str
    university_id: int
    faculty_id: int | None = None
    department_id: int | None = None
    program_id: int | None = None


class MeOut(BaseModel):
    id: int
    email: str
    first_name: str
    last_name: str
    roles: list[RoleOut]
    permissions: list[str]


@router.post("/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = get_user_by_email(db, data.email)
    # same error for unknown email / wrong password / disabled account
    if user is None or not user.is_active or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials")
    user.last_login = datetime.now(timezone.utc)
    db.commit()
    return TokenOut(access_token=create_access_token(user.id))


@router.get("/me", response_model=MeOut)
def me(user: Users = Depends(get_current_user), db: Session = Depends(get_db)):
    return MeOut(
        id=user.id,
        email=user.email,
        first_name=user.first_name,
        last_name=user.last_name,
        roles=get_user_roles(db, user.id),
        permissions=sorted(get_permission_codes(db, user.id)),
    )
