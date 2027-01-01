"""Small factory that builds list / create / update / delete endpoints for a model.

Rules applied to every resource it builds:
  * reading needs a logged-in user; writing needs the `org.manage` permission
  * duplicate codes -> 409 `duplicate`; unknown parent -> 422 `invalid_reference`;
    bad values (e.g. end date before start date) -> 422 `invalid_value`
  * a row that still has children cannot be deleted -> 409 `has_children`
  * every create / update / delete is written to audit_logs
NOTE: no `from __future__ import annotations` here - FastAPI needs the real classes.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_permission
from app.core.database import get_db
from app.models import AuditLogs

PG_UNIQUE, PG_FOREIGN_KEY, PG_CHECK = "23505", "23503", "23514"


def _raise_for_integrity(e: IntegrityError):
    code = getattr(e.orig, "pgcode", None)
    if code == PG_UNIQUE:
        raise HTTPException(status.HTTP_409_CONFLICT, "duplicate")
    if code == PG_FOREIGN_KEY:
        raise HTTPException(422, "invalid_reference")
    if code == PG_CHECK:
        raise HTTPException(422, "invalid_value")
    raise e


def _audit(db: Session, user, action: str, entity: str, entity_id: int, details: str | None = None):
    db.add(AuditLogs(user_id=user.id, action=f"{entity}.{action}", entity_type=entity,
                     entity_id=entity_id, details=details))


def make_crud_router(*, prefix, tag, model, entity, create_schema, update_schema, out_schema,
                     filters=(), children=(), pre_save=None, writer_permission="org.manage",
                     scope_filter=None, validate_create=None):
    """children: [(ChildModel, "fk_column_name"), ...] that block deletion.
    pre_save(db, obj): optional hook run before the row is written."""
    router = APIRouter(prefix=prefix, tags=[tag])
    writer = require_permission(writer_permission)

    def _scoped(stmt, db, user):
        return stmt.where(scope_filter(db, user)) if scope_filter else stmt

    @router.get("", response_model=list[out_schema])
    def list_items(request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
        stmt = _scoped(select(model), db, user).order_by(model.id)
        for name in filters:
            raw = request.query_params.get(name)
            if raw is not None:
                try:
                    stmt = stmt.where(getattr(model, name) == int(raw))
                except ValueError:
                    raise HTTPException(422, f"bad_{name}")
        return db.scalars(stmt).all()

    @router.post("", response_model=out_schema, status_code=status.HTTP_201_CREATED)
    def create_item(data: create_schema, db: Session = Depends(get_db), user=Depends(writer)):
        if validate_create:
            validate_create(db, data, user)
        obj = model(**data.model_dump())
        try:
            if pre_save:
                pre_save(db, obj)
            db.add(obj)
            db.flush()
            _audit(db, user, "create", entity, obj.id)
            db.commit()
        except IntegrityError as e:
            db.rollback()
            _raise_for_integrity(e)
        return obj

    @router.patch("/{item_id}", response_model=out_schema)
    def update_item(item_id: int, data: update_schema, db: Session = Depends(get_db), user=Depends(writer)):
        obj = db.scalars(_scoped(select(model).where(model.id == item_id), db, user)).first()
        if obj is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        changes = data.model_dump(exclude_unset=True)
        for key, value in changes.items():
            setattr(obj, key, value)
        try:
            if pre_save:
                pre_save(db, obj)
            db.flush()
            _audit(db, user, "update", entity, obj.id, details=", ".join(sorted(changes)))
            db.commit()
        except IntegrityError as e:
            db.rollback()
            _raise_for_integrity(e)
        return obj

    @router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_item(item_id: int, db: Session = Depends(get_db), user=Depends(writer)):
        obj = db.scalars(_scoped(select(model).where(model.id == item_id), db, user)).first()
        if obj is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "not_found")
        for child, column in children:
            if db.scalars(select(child.id).where(getattr(child, column) == item_id).limit(1)).first():
                raise HTTPException(status.HTTP_409_CONFLICT, "has_children")
        _audit(db, user, "delete", entity, item_id)
        db.delete(obj)
        db.commit()

    return router
