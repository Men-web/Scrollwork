"""日记 /records（阶段2，D94/D126）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import not_found
from app.core.fuzzy import char_count, fuzzy_match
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
    order = stmt.order_by(Record.day.desc(), Record.created_at.desc())
    if kw:
        rows = [r for r in db.scalars(order).all() if fuzzy_match(r.content, kw)]
        total = len(rows)
        rows = rows[offset:offset + limit]
    else:
        total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rows = db.scalars(order.limit(limit).offset(offset)).all()
    return Paginated(items=[_out(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/stats")
def records_stats(db: Session = Depends(get_db)):
    """日记总篇数与总字数（去掉图片语法与空白，与前端口径一致）。"""
    contents = db.scalars(select(Record.content).where(Record.user_id == settings.DEFAULT_USER_ID)).all()
    return {"total": len(contents), "total_chars": sum(char_count(c) for c in contents)}


@router.post("", response_model=RecordOut, status_code=201)
def create_record(body: RecordIn, db: Session = Depends(get_db)):
    """一天一篇：同日已有日记时更新该篇，避免弱网重发/离线重放留下重复记录。"""
    existing = db.scalar(
        select(Record)
        .where(Record.user_id == settings.DEFAULT_USER_ID, Record.day == body.day)
        .order_by(Record.created_at.asc())
    )
    if existing:
        existing.content = body.content
        if body.title is not None:
            existing.title = body.title
        existing.updated_at = datetime.now().isoformat()
        db.commit()
        db.refresh(existing)
        return _out(existing)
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
    if data.get("day") and data["day"] != r.day:
        from app.core.errors import bad_request
        clash = db.scalar(
            select(Record.id).where(
                Record.user_id == settings.DEFAULT_USER_ID,
                Record.day == data["day"],
                Record.id != r.id,
            )
        )
        if clash:
            raise bad_request("该日期已有日记，一天只能有一篇")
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
