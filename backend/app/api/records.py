"""日记 /records（阶段2，D94/D126）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import not_found
from app.db import get_db
from app.models import Record
from app.schemas.common import Paginated

router = APIRouter(prefix="/records", tags=["日记"])


class RecordIn(BaseModel):
    content: str = Field(min_length=1)
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: str | None = None


class RecordPatch(BaseModel):
    content: str | None = None
    day: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: str | None = None


class RecordOut(BaseModel):
    id: str
    content: str
    day: str
    title: str | None = None
    created_at: str
    updated_at: str

    model_config = {"from_attributes": True}


def _out(r: Record) -> RecordOut:
    return RecordOut.model_validate(r)


@router.get("", response_model=Paginated[RecordOut])
def list_records(
    day: str | None = None,
    day_from: str | None = None,
    day_to: str | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    kw = (q or '').strip()
    stmt = select(Record).where(Record.user_id == settings.DEFAULT_USER_ID)
    if day:
        stmt = stmt.where(Record.day == day)
    if day_from:
        stmt = stmt.where(Record.day >= day_from)
    if day_to:
        stmt = stmt.where(Record.day <= day_to)
    if kw:
        escaped = kw.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
        stmt = stmt.where(Record.content.ilike(f'%{escaped}%', escape='\\'))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Record.day.desc(), Record.created_at.desc()).limit(limit).offset(offset)).all()
    return Paginated(items=[_out(r) for r in rows], total=total, limit=limit, offset=offset)


@router.post("", response_model=RecordOut, status_code=201)
def create_record(body: RecordIn, db: Session = Depends(get_db)):
    r = Record(user_id=settings.DEFAULT_USER_ID, content=body.content, day=body.day, title=body.title)
    db.add(r)
    db.commit()
    db.refresh(r)
    return _out(r)


@router.get("/{rid}", response_model=RecordOut)
def get_record(rid: str, db: Session = Depends(get_db)):
    r = db.get(Record, rid)
    if not r or r.user_id != settings.DEFAULT_USER_ID:
        raise not_found("日记", rid)
    return _out(r)


@router.patch("/{rid}", response_model=RecordOut)
def patch_record(rid: str, body: RecordPatch, db: Session = Depends(get_db)):
    r = db.get(Record, rid)
    if not r or r.user_id != settings.DEFAULT_USER_ID:
        raise not_found("日记", rid)
    data = body.model_dump(exclude_unset=True)
    if not data:
        from app.core.errors import bad_request
        raise bad_request("至少修改一项")
    for key, value in data.items():
        setattr(r, key, value)
    r.updated_at = datetime.now().isoformat()
    db.commit()
    db.refresh(r)
    return _out(r)


@router.delete("/{rid}", status_code=204)
def delete_record(rid: str, db: Session = Depends(get_db)):
    r = db.get(Record, rid)
    if not r or r.user_id != settings.DEFAULT_USER_ID:
        raise not_found("日记", rid)
    db.delete(r)
    db.commit()
