"""代办 /api/todos：第一版最小 CRUD（标题/说明/截止日/优先级/分类/完成态）。"""
from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, not_found
from app.core.fuzzy import fuzzy_match
from app.db import get_db
from app.models import Todo
from app.schemas.common import Paginated

router = APIRouter(tags=["代办"])
UID = settings.DEFAULT_USER_ID
DAY_RE = r"^\d{4}-\d{2}-\d{2}$"
PRIORITIES = {"low", "medium", "high"}


def _today() -> str:
    return date.today().isoformat()


def _clean(v: str | None) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


class TodoIn(BaseModel):
    title: str = Field(min_length=1)
    note: str | None = None
    due_day: str | None = None
    priority: str = "medium"
    category: str | None = None
    done: bool = False
    created_day: str | None = None

    @field_validator("title")
    @classmethod
    def _valid_title(cls, v):
        s = (v or "").strip()
        if not s:
            raise ValueError("标题不能为空")
        return s

    @field_validator("due_day", "created_day")
    @classmethod
    def _valid_day(cls, v):
        if v in (None, ""):
            return None
        import re
        if not re.match(DAY_RE, v):
            raise ValueError("日期格式须为 YYYY-MM-DD")
        return v

    @field_validator("priority")
    @classmethod
    def _valid_priority(cls, v):
        if v not in PRIORITIES:
            raise ValueError("priority 只能是 low|medium|high")
        return v


class TodoPatch(BaseModel):
    title: str | None = None
    note: str | None = None
    due_day: str | None = None
    priority: str | None = None
    category: str | None = None
    done: bool | None = None
    created_day: str | None = None

    @field_validator("due_day", "created_day")
    @classmethod
    def _valid_day(cls, v):
        if v in (None, ""):
            return None
        import re
        if not re.match(DAY_RE, v):
            raise ValueError("日期格式须为 YYYY-MM-DD")
        return v

    @field_validator("priority")
    @classmethod
    def _valid_priority(cls, v):
        if v is not None and v not in PRIORITIES:
            raise ValueError("priority 只能是 low|medium|high")
        return v


class TodoOut(BaseModel):
    id: str
    title: str
    note: str | None = None
    due_day: str | None = None
    priority: str
    category: str | None = None
    done: bool
    created_day: str
    created_at: str
    updated_at: str
    completed_at: str | None = None

    model_config = {"from_attributes": True}


def _out(t: Todo) -> TodoOut:
    return TodoOut.model_validate(t)


@router.get("/todos", response_model=Paginated[TodoOut])
def list_todos(
    status: str = "all",       # all | active | done
    category: str | None = None,
    q: str | None = None,
    limit: int = 5000,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    if status not in {"all", "active", "done"}:
        raise bad_request("status 只能是 all|active|done")
    query = select(Todo).where(Todo.user_id == UID)
    if status == "active":
        query = query.where(Todo.done.is_(False))
    elif status == "done":
        query = query.where(Todo.done.is_(True))
    if category:
        query = query.where(Todo.category == category)
    rows = list(db.scalars(query).all())
    if q and q.strip():
        rows = [t for t in rows if fuzzy_match((t.title or "") + "\n" + (t.note or ""), q)]
    # 未完成优先，其次截止日近的在前（无截止日排后），同档按创建时间倒序
    rows.sort(key=lambda t: t.created_at or "", reverse=True)
    rows.sort(key=lambda t: (t.done, t.due_day or "9999-12-31"))
    total = len(rows)
    limit = max(1, min(limit, 5000))
    offset = max(0, offset)
    return Paginated(items=[_out(t) for t in rows[offset:offset + limit]], total=total, limit=limit, offset=offset)


@router.post("/todos", response_model=TodoOut, status_code=201)
def create_todo(body: TodoIn, db: Session = Depends(get_db)):
    now = date.today().isoformat()
    t = Todo(
        user_id=UID, title=body.title.strip(), note=_clean(body.note),
        due_day=body.due_day, priority=body.priority, category=_clean(body.category),
        done=body.done, created_day=body.created_day or now,
        completed_at=now if body.done else None,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return _out(t)


@router.get("/todos/{tid}", response_model=TodoOut)
def get_todo(tid: str, db: Session = Depends(get_db)):
    t = db.get(Todo, tid)
    if not t or t.user_id != UID:
        raise not_found("代办", tid)
    return _out(t)


@router.patch("/todos/{tid}", response_model=TodoOut)
def patch_todo(tid: str, body: TodoPatch, db: Session = Depends(get_db)):
    t = db.get(Todo, tid)
    if not t or t.user_id != UID:
        raise not_found("代办", tid)
    data = body.model_dump(exclude_unset=True)
    if "title" in data:
        title = (data["title"] or "").strip()
        if not title:
            raise bad_request("标题不能为空")
        data["title"] = title
    for key in ("note", "category"):
        if key in data:
            data[key] = _clean(data[key])
    if "done" in data and data["done"] is not None:
        data["completed_at"] = date.today().isoformat() if data["done"] else None
    for key, value in data.items():
        setattr(t, key, value)
    db.commit()
    db.refresh(t)
    return _out(t)


@router.delete("/todos/{tid}", status_code=204)
def delete_todo(tid: str, db: Session = Depends(get_db)):
    t = db.get(Todo, tid)
    if not t or t.user_id != UID:
        raise not_found("代办", tid)
    db.delete(t)
    db.commit()
