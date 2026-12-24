
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Users
from app.services.users import get_permission_codes
from app.services.user_management import (
    UserManagementAccessError,
    get_user_management_context,
)

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Users:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "not_authenticated",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if creds is None:
        raise unauthorized

    user_id = decode_access_token(creds.credentials)

    if user_id is None:
        raise unauthorized

    user = db.get(Users, user_id)

    if user is None or not user.is_active:
        raise unauthorized

    return user


def require_permission(code: str):
    """Dependency factory: Depends(require_permission('user.manage'))."""

    def checker(
        user: Users = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Users:
        if code not in get_permission_codes(db, user.id):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "forbidden",
            )

        return user

    return checker


def require_any_permission(*codes: str):
    """Dependency factory: passes when the user has at least one permission."""

    def checker(
        user: Users = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> Users:
        if not set(codes) & get_permission_codes(db, user.id):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "forbidden",
            )

        return user

    return checker


def require_user_management_access():
    """Provides the authenticated user and their authorized management scope."""

    def checker(
        user: Users = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> dict:
        try:
            context = get_user_management_context(db, user.id)
        except UserManagementAccessError:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "user_management_access_denied",
            )

        return {
            "user": user,
            **context,
        }

    return checker
