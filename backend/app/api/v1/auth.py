
import logging
import secrets
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx
from authlib.common.errors import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, verify_password
from app.core.rate_limit import limiter
from app.models import Users
from app.services.google_login_codes import (
    consume_google_login_code,
    create_google_login_code,
)
from app.services.users import (
    get_permission_codes,
    get_user_by_email,
    get_user_roles,
)


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])

settings = get_settings()

oauth = OAuth()

oauth.register(
    name="google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    client_kwargs={
        "scope": "openid email profile",
        "code_challenge_method": "S256",
    },
)


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class GoogleCodeIn(BaseModel):
    code: str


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


def google_callback_redirect(**params: str) -> RedirectResponse:
    allowed_origins = settings.cors_origin_list

    if not allowed_origins:
        raise RuntimeError("frontend_origin_not_configured")

    frontend_url = allowed_origins[0].rstrip("/")
    query = urlencode(params)

    response = RedirectResponse(
        f"{frontend_url}/auth/google/callback?{query}",
        status_code=status.HTTP_302_FOUND,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Pragma"] = "no-cache"
    response.headers["Referrer-Policy"] = "no-referrer"

    return response


@router.get("/google/login")
async def google_login(request: Request):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="google_login_not_configured",
        )

    nonce = secrets.token_urlsafe(32)

    return await oauth.google.authorize_redirect(
        request,
        settings.google_redirect_uri,
        nonce=nonce,
    )


@router.post("/login", response_model=TokenOut)
@limiter.limit("5/minute", exempt_when=lambda: not settings.is_production)
def login(request: Request, data: LoginIn, db: Session = Depends(get_db)):
    user = get_user_by_email(db, data.email)

    if (
        user is None
        or not user.is_active
        or not verify_password(data.password, user.password_hash)
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "invalid_credentials",
        )

    user.last_login = datetime.now(timezone.utc)
    db.commit()

    return TokenOut(access_token=create_access_token(user.id))


@router.get("/google/callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    try:
        token = await oauth.google.authorize_access_token(request)
        user_info = token.get("userinfo")

        if not user_info:
            return google_callback_redirect(error="google_auth_failed")

        email = user_info.get("email")
        email_verified = user_info.get("email_verified")
        google_sub = user_info.get("sub")

        if not email or email_verified is not True or not google_sub:
            return google_callback_redirect(
                error="google_account_not_verified"
            )

        user = get_user_by_email(db, email)

        if user is None or not user.is_active:
            return google_callback_redirect(error="account_not_found")

        user.last_login = datetime.now(timezone.utc)
        db.commit()

        temporary_code = create_google_login_code(db, user.id)

        return google_callback_redirect(code=temporary_code)

    except (OAuthError, JoseError, httpx.HTTPError):
        db.rollback()
        logger.exception("Google OAuth callback failed")
        return google_callback_redirect(error="google_auth_failed")


@router.post("/google/exchange", response_model=TokenOut)
@limiter.limit("10/minute", exempt_when=lambda: not settings.is_production)
def google_exchange(request: Request, data: GoogleCodeIn, db: Session = Depends(get_db)):
    user_id = consume_google_login_code(db, data.code)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_or_expired_google_code",
        )

    user = db.get(Users, user_id)

    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_credentials",
        )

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
