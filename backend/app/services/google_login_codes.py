
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models import GoogleLoginCode


CODE_TTL_SECONDS = 120


def create_google_login_code(db: Session, user_id: int) -> str:
    raw_code = secrets.token_urlsafe(32)
    code_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()

    db.add(
        GoogleLoginCode(
            code_hash=code_hash,
            user_id=user_id,
            expires_at=datetime.now(timezone.utc)
            + timedelta(seconds=CODE_TTL_SECONDS),
        )
    )
    db.commit()

    return raw_code


def consume_google_login_code(db: Session, raw_code: str) -> int | None:
    code_hash = hashlib.sha256(raw_code.encode("utf-8")).hexdigest()
    now = datetime.now(timezone.utc)

    result = db.execute(
        update(GoogleLoginCode)
        .where(
            GoogleLoginCode.code_hash == code_hash,
            GoogleLoginCode.consumed_at.is_(None),
            GoogleLoginCode.expires_at > now,
        )
        .values(consumed_at=now)
        .returning(GoogleLoginCode.user_id)
    )

    user_id = result.scalar_one_or_none()
    db.commit()

    return user_id