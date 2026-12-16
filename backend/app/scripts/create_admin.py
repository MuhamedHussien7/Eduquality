"""Create the first Super Admin.

Docker:   docker compose exec api python -m app.scripts.create_admin --email you@x.com --password 'Secret123'
Local:    python -m app.scripts.create_admin --email you@x.com --password 'Secret123'
"""
import argparse
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import Universities
from app.services.users import UserServiceError, create_user


def main() -> int:
    p = argparse.ArgumentParser(description="Create a Super Admin user")
    p.add_argument("--email", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--first-name", default="Admin")
    p.add_argument("--last-name", default="User")
    p.add_argument("--university-code", default="BSU")
    a = p.parse_args()

    with SessionLocal() as db:
        uni = db.scalars(select(Universities).where(Universities.code == a.university_code)).first()
        if uni is None:
            print(f"University '{a.university_code}' not found.", file=sys.stderr)
            return 1
        try:
            user = create_user(db, email=a.email, password=a.password, first_name=a.first_name,
                               last_name=a.last_name, role_code="super_admin", university_id=uni.id)
        except UserServiceError as e:
            print(f"Error: {e.message}", file=sys.stderr)
            return 1
    print(f"Created super admin #{user.id}: {user.email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
