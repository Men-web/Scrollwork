"""账本 /ledger-*（阶段5，D127-D139，D170 金额定点字符串）。AI 只读。"""
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, conflict, not_found
from app.db import get_db
from app.models import (
    LedgerDimension as Dim,
    LedgerDimensionValue as DimVal,
    LedgerEntry as Entry,
    LedgerEntryTagValue as TagVal,
)
from app.schemas.common import MoneyMixin, Paginated

router = APIRouter(tags=["账本"])
UID = settings.DEFAULT_USER_ID
ZERO = Decimal("0.00")


def dec(value: str | Decimal) -> Decimal:
    try:
        return Decimal(str(value)).quantize(Decimal("0.01"))
    except Exception:
        raise bad_request("金额格式非法", {"value": str(value)})


# ---------- schemas ----------
class DimIn(BaseModel):
    name: str = Field(min_length=1)


class DimOut(BaseModel):
    id: str
    name: str
    model_config = {"from_attributes": True}


class DimValIn(BaseModel):
    dimension_id: str
    name: str = Field(min_length=1)
    initial_balance: str | None = None


class DimValOut(MoneyMixin):
    id: str
    dimension_id: str
    name: str
    initial_balance: Decimal | str | None = None  # ORM 给 Decimal，序列化器统一出定点字符串
    model_config = {"from_attributes": True}


class EntryIn(BaseModel):
    amount: str
    day: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    note: str | None = None
    kind: str = "expense"  # income | expense | transfer（transfer 不影响余额/统计）
    category: str | None = None
    tag_values: dict[str, str] = Field(default_factory=dict)  # dimension_id -> value_id

    @field_validator("kind")
    @classmethod
    def _valid_kind(cls, v):
        if v not in {"income", "expense", "transfer"}:
            raise ValueError("kind 只能是 income|expense|transfer")
        return v


class EntryOut(MoneyMixin):
    id: str
    amount: Decimal | str
    day: str
    note: str | None = None
    kind: str | None = None
    category: str | None = None
    created_at: str
    tag_values: dict[str, str] = Field(default_factory=dict)


class BalanceRow(MoneyMixin):
    value_id: str
    name: str
    initial_balance: Decimal | str
    balance: Decimal | str


class StatRow(MoneyMixin):
    period: str
    income: Decimal | str
    expense: Decimal | str
    net: Decimal | str


# ---------- helpers ----------
def _tags_of(db: Session, eid: str) -> dict[str, str]:
    rows = db.scalars(select(TagVal).where(TagVal.entry_id == eid)).all()
    return {r.dimension_id: r.value_id for r in rows}


def _entry_out(db: Session, e: Entry) -> EntryOut:
    return EntryOut(
        id=e.id, amount=dec(str(e.amount)), day=e.day, note=e.note,
        kind=e.kind, category=e.category,
        created_at=e.created_at, tag_values=_tags_of(db, e.id),
    )


def _is_expense(db: Session, e: Entry, expense_ids: set[str]) -> bool:
    """收支方向：优先用显式 kind；旧账目(kind 为空)回退到命中"支出"维度值。"""
    if e.kind in {"income", "expense"}:
        return e.kind == "expense"
    if e.kind == "transfer":
        return False
    tag = _tags_of(db, e.id)
    return any(vid in expense_ids for vid in tag.values())


def _set_tags(db: Session, eid: str, tag_values: dict[str, str]) -> None:
    # 校验：每个 dimension_id/value_id 存在且匹配
    for dim_id, val_id in tag_values.items():
        dim = db.get(Dim, dim_id)
        if not dim or dim.user_id != UID:
            raise bad_request("维度不存在", {"dimension_id": dim_id})
        val = db.get(DimVal, val_id)
        if not val or val.dimension_id != dim_id:
            raise bad_request("维度值不属于该维度", {"dimension_id": dim_id, "value_id": val_id})
    db.query(TagVal).filter(TagVal.entry_id == eid).delete()
    for dim_id, val_id in tag_values.items():
        db.add(TagVal(entry_id=eid, dimension_id=dim_id, value_id=val_id))


# ---------- dimensions ----------
@router.get("/ledger-dimensions", response_model=list[DimOut])
def list_dims(db: Session = Depends(get_db)):
    return list(db.scalars(select(Dim).where(Dim.user_id == UID).order_by(Dim.name)).all())


@router.post("/ledger-dimensions", response_model=DimOut, status_code=201)
def create_dim(body: DimIn, db: Session = Depends(get_db)):
    if db.scalar(select(Dim).where(Dim.user_id == UID, Dim.name == body.name)):
        raise conflict("维度已存在", {"name": body.name})
    d = Dim(user_id=UID, name=body.name)
    db.add(d)
    db.commit()
    db.refresh(d)
    return DimOut.model_validate(d)


@router.patch("/ledger-dimensions/{did}", response_model=DimOut)
def patch_dim(did: str, body: DimIn, db: Session = Depends(get_db)):
    d = db.get(Dim, did)
    if not d or d.user_id != UID:
        raise not_found("维度", did)
    d.name = body.name
    db.commit()
    db.refresh(d)
    return DimOut.model_validate(d)


@router.delete("/ledger-dimensions/{did}", status_code=204)
def delete_dim(did: str, db: Session = Depends(get_db)):
    d = db.get(Dim, did)
    if not d or d.user_id != UID:
        raise not_found("维度", did)
    # 连带删维度值、账目在该维度上的标签
    val_ids = list(db.scalars(select(DimVal.id).where(DimVal.dimension_id == did)).all())
    if val_ids:
        db.query(TagVal).filter(TagVal.value_id.in_(val_ids)).delete(synchronize_session=False)
    db.query(DimVal).filter(DimVal.dimension_id == did).delete(synchronize_session=False)
    db.delete(d)
    db.commit()


# ---------- dimension values ----------
@router.get("/ledger-dimension-values", response_model=list[DimValOut])
def list_dim_vals(dimension_id: str | None = None, db: Session = Depends(get_db)):
    q = select(DimVal).where(DimVal.user_id == UID)
    if dimension_id:
        q = q.where(DimVal.dimension_id == dimension_id)
    return list(db.scalars(q.order_by(DimVal.name)).all())


@router.post("/ledger-dimension-values", response_model=DimValOut, status_code=201)
def create_dim_val(body: DimValIn, db: Session = Depends(get_db)):
    dim = db.get(Dim, body.dimension_id)
    if not dim or dim.user_id != UID:
        raise not_found("维度", body.dimension_id)
    if db.scalar(select(DimVal).where(DimVal.dimension_id == body.dimension_id, DimVal.name == body.name)):
        raise conflict("维度值已存在", {"name": body.name})
    v = DimVal(user_id=UID, dimension_id=body.dimension_id, name=body.name,
               initial_balance=dec(body.initial_balance) if body.initial_balance else None)
    db.add(v)
    db.commit()
    db.refresh(v)
    return DimValOut.model_validate(v)


@router.patch("/ledger-dimension-values/{vid}", response_model=DimValOut)
def patch_dim_val(vid: str, body: DimValIn, db: Session = Depends(get_db)):
    v = db.get(DimVal, vid)
    if not v or v.user_id != UID:
        raise not_found("维度值", vid)
    v.name = body.name
    if body.initial_balance is not None:
        v.initial_balance = dec(body.initial_balance)
    db.commit()
    db.refresh(v)
    return DimValOut.model_validate(v)


@router.delete("/ledger-dimension-values/{vid}", status_code=204)
def delete_dim_val(vid: str, db: Session = Depends(get_db)):
    v = db.get(DimVal, vid)
    if not v or v.user_id != UID:
        raise not_found("维度值", vid)
    db.query(TagVal).filter(TagVal.value_id == vid).delete(synchronize_session=False)
    db.delete(v)
    db.commit()


# ---------- entries ----------
@router.get("/ledger-entries", response_model=Paginated[EntryOut])
def list_entries(
    request: Request,
    day_from: str | None = None,
    day_to: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
):
    q = select(Entry).where(Entry.user_id == UID)
    if day_from:
        q = q.where(Entry.day >= day_from)
    if day_to:
        q = q.where(Entry.day <= day_to)
    # 通用维度过滤 dim_<dimension_id>=<value_id>（AI 只读查询，D138）
    for key, value in request.query_params.items():
        if key.startswith("dim_") and value:
            dim_id = key[4:]
            q = q.where(Entry.id.in_(
                select(TagVal.entry_id).where(TagVal.dimension_id == dim_id, TagVal.value_id == value)
            ))
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Entry.day.desc(), Entry.created_at.desc()).limit(limit).offset(offset)).all()
    return Paginated(items=[_entry_out(db, e) for e in rows], total=total, limit=limit, offset=offset)


@router.post("/ledger-entries", response_model=EntryOut, status_code=201)
def create_entry(body: EntryIn, db: Session = Depends(get_db)):
    e = Entry(user_id=UID, amount=abs(dec(body.amount)), day=body.day, note=body.note,
              kind=body.kind, category=(body.category or "").strip() or None)
    db.add(e)
    db.flush()
    _set_tags(db, e.id, body.tag_values)
    db.commit()
    db.refresh(e)
    return _entry_out(db, e)


@router.get("/ledger-entries/{eid}", response_model=EntryOut)
def get_entry(eid: str, db: Session = Depends(get_db)):
    e = db.get(Entry, eid)
    if not e or e.user_id != UID:
        raise not_found("账目", eid)
    return _entry_out(db, e)


@router.patch("/ledger-entries/{eid}", response_model=EntryOut)
def patch_entry(eid: str, body: EntryIn, db: Session = Depends(get_db)):
    e = db.get(Entry, eid)
    if not e or e.user_id != UID:
        raise not_found("账目", eid)
    e.amount = abs(dec(body.amount))
    e.day = body.day
    e.note = body.note
    e.kind = body.kind
    e.category = (body.category or "").strip() or None
    _set_tags(db, eid, body.tag_values)
    db.commit()
    db.refresh(e)
    return _entry_out(db, e)


@router.delete("/ledger-entries/{eid}", status_code=204)
def delete_entry(eid: str, db: Session = Depends(get_db)):
    e = db.get(Entry, eid)
    if not e or e.user_id != UID:
        raise not_found("账目", eid)
    db.query(TagVal).filter(TagVal.entry_id == eid).delete(synchronize_session=False)
    db.delete(e)
    db.commit()


# ---------- balance & stats ----------
@router.get("/ledger/balance", response_model=list[BalanceRow])
def balance(dimension_id: str, db: Session = Depends(get_db)):
    """账户余额 = 初始余额 + Σ(收入账目) - Σ(支出账目)，实时算、不存快照（D132/D134）。

    收支方向：账目在任意维度上命中名为"支出"的维度值 → 支出（负），否则收入（正）。
    账目须同时在该 dimension_id 上挂了账户值，才计入对应账户。
    """
    dim = db.get(Dim, dimension_id)
    if not dim or dim.user_id != UID:
        raise not_found("维度", dimension_id)

    expense_ids = set(db.scalars(
        select(DimVal.id).where(DimVal.user_id == UID, DimVal.name.in_(["支出", "expense"]))
    ).all())

    values = list(db.scalars(select(DimVal).where(DimVal.dimension_id == dimension_id)).all())
    delta: dict[str, Decimal] = defaultdict(lambda: ZERO)

    # 找到每笔账目的账户值 + 金额 + 是否支出
    entries = db.scalars(select(Entry).where(Entry.user_id == UID)).all()
    for e in entries:
        acct = db.execute(
            select(TagVal.value_id).where(TagVal.entry_id == e.id, TagVal.dimension_id == dimension_id)
        ).scalar_one_or_none()
        if not acct:
            continue
        amt = dec(str(e.amount))
        if e.kind == "transfer":
            continue  # 转账不-impact余额（两账户各自记 income/expense）
        is_expense = _is_expense(db, e, expense_ids)
        delta[acct] += -amt if is_expense else amt

    return [
        BalanceRow(
            value_id=v.id, name=v.name,
            initial_balance=dec(str(v.initial_balance)) if v.initial_balance is not None else ZERO,
            balance=(dec(str(v.initial_balance)) if v.initial_balance is not None else ZERO) + delta.get(v.id, ZERO),
        )
        for v in values
    ]


@router.get("/ledger/stats", response_model=list[StatRow])
def stats(
    day_from: str,
    day_to: str,
    group_by: str = "month",
    db: Session = Depends(get_db),
):
    if group_by not in {"week", "month"}:
        raise bad_request("group_by 只能是 week|month")
    expense_ids = set(db.scalars(
        select(DimVal.id).where(DimVal.user_id == UID, DimVal.name.in_(["支出", "expense"]))
    ).all())

    entries = list(db.scalars(
        select(Entry).where(Entry.user_id == UID, Entry.day >= day_from, Entry.day <= day_to)
    ).all())
    buckets: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"income": ZERO, "expense": ZERO})
    for e in entries:
        d = date.fromisoformat(e.day)
        if group_by == "week":
            key = f"{d.isocalendar().year}-W{d.isocalendar().week:02d}"
        else:
            key = d.strftime("%Y-%m")
        if e.kind == "transfer":
            continue
        is_expense = _is_expense(db, e, expense_ids)
        amt = dec(str(e.amount))
        buckets[key]["expense" if is_expense else "income"] += amt

    return [
        StatRow(period=k, income=v["income"], expense=v["expense"], net=v["income"] - v["expense"])
        for k, v in sorted(buckets.items())
    ]
