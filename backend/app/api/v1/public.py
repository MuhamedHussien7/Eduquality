"""Endpoints a student uses WITHOUT logging in (anonymous survey link)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Surveys
from app.services.surveys import SurveyError, public_view, submit_response

router = APIRouter(prefix="/public", tags=["public"])


def _survey(db: Session, token: str) -> Surveys:
    s = db.scalars(select(Surveys).where(Surveys.public_token == token)).first()
    if s is None:
        raise HTTPException(404, "not_found")
    return s


class AnswerIn(BaseModel):
    question_id: int
    option_id: int | None = None
    text: str | None = None
    number: float | None = None


class ResponseIn(BaseModel):
    client_token: str = Field(min_length=16, max_length=100)
    answers: list[AnswerIn] = Field(max_length=200)


@router.get("/surveys/{token}")
def get_survey(token: str, db: Session = Depends(get_db)):
    return public_view(db, _survey(db, token))


@router.post("/surveys/{token}/responses", status_code=201)
def submit(token: str, data: ResponseIn, db: Session = Depends(get_db)):
    survey = _survey(db, token)
    try:
        submit_response(db, survey, data.client_token, [a.model_dump() for a in data.answers])
    except SurveyError as e:
        raise HTTPException(e.status, e.code)
    return {"ok": True}
