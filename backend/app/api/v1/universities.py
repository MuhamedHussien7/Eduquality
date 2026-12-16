from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Universities

router = APIRouter(prefix="/universities", tags=["organization"])


class UniversityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    country: str | None = None
    city: str | None = None


@router.get("", response_model=list[UniversityOut])
def list_universities(db: Session = Depends(get_db)):
    """First real endpoint: proves the ORM models talk to the database."""
    return db.scalars(select(Universities).order_by(Universities.name)).all()
