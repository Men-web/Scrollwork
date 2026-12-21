"""投喂素材收集 + 压缩 + 调用 memory__ingest（V2 阶段2，D20/D19/D73）。

职责（严格按契约）：
- 素材范围：对话（messages）+ 日记（records）。**不含**文件、世界状态、账本（D20/D72/D57/D123）。
- 压缩：assistant 侧内容超长 → 后端确定性截取（不调 LLM，D19/D73）；user 原文一字不动。
- 角色：对话类带 role_id（D43，取消息自身 role_id，缺失回退会话 role_id）；日记不带（D44）。
- 增量：按 created_at 用 IngestCursor 游标，只投新增，避免每天重复投喂。
- 触发：手动（API）与每日定时（scheduler）走同一个 run_ingest。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import IngestCursor, Message, Record, Session as SessionModel
from app.providers.memory import make_item
from app.services.injection_service import rebuild_injection
from app.services.memory_service import memory_service

UID = settings.DEFAULT_USER_ID


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compress_assistant(text: str) -> str:
    """确定性截取（不调 LLM，D19/D73）：保留开头 + 结尾，中间省略。user 侧不调用本函数。"""
    if not text or len(text) <= settings.MEMORY_COMPRESS_CHARS:
        return text
    n = settings.MEMORY_COMPRESS_CHARS
    head = n * 2 // 3
    tail = n - head
    return f"{text[:head]}\n…（中间已压缩，原文 {len(text)} 字）…\n{text[-tail:]}"


def _get_cursor(db: Session, source: str) -> IngestCursor:
    cur = db.get(IngestCursor, (UID, source))
    if cur is None:
        cur = IngestCursor(user_id=UID, source=source, last_created_at=None, last_count=0)
        db.add(cur)
        db.flush()
    return cur


def collect_dialogues(db: Session, since: str | None) -> tuple[list[dict], str | None]:
    """收集 App agent 对话消息。只取 kind=body（排除 trigger 等系统消息）。"""
    q = select(Message).where(Message.user_id == UID, Message.kind == "body")
    if since:
        q = q.where(Message.created_at > since)
    q = q.order_by(Message.created_at, Message.id)
    rows = list(db.scalars(q).all())

    # 预取会话 role_id，消息自身 role_id 优先（D43）
    sess_roles: dict[str, str | None] = {}
    items = []
    for m in rows:
        if m.session_id not in sess_roles:
            s = db.get(SessionModel, m.session_id)
            sess_roles[m.session_id] = getattr(s, "role_id", None) if s else None
        role_id = m.role_id or sess_roles.get(m.session_id) or ""
        text = m.content or ""
        if m.role == "assistant":
            text = compress_assistant(text)  # 只压缩 LLM 侧；user 原文不动
        items.append(make_item(
            text=text,
            kind="dialogue_agent",
            speaker=m.role or "user",
            role_id=role_id,
            day=(m.created_at or "")[:10],
            locator=f"session:{m.session_id}#msg:{m.id}",
            revision=1,
            updated_at=m.created_at or "",
        ))
    new_cursor = rows[-1].created_at if rows else since
    return items, new_cursor


def collect_diaries(db: Session, since: str | None) -> tuple[list[dict], str | None]:
    """收集日记（md 正文 + 日期）。整篇一条，不带 role_id（D44/D94）。

    D95 分段（按自然段切多条）属阶段7条件触发，未给真实例子前不动，这里保持整篇。
    """
    q = select(Record).where(Record.user_id == UID)
    if since:
        q = q.where(Record.created_at > since)
    q = q.order_by(Record.created_at, Record.id)
    rows = list(db.scalars(q).all())
    items = []
    for r in rows:
        body = r.content or ""
        if r.title:
            body = f"# {r.title}\n\n{body}"  # md 正文带标题
        items.append(make_item(
            text=body,
            kind="diary",
            speaker="user",
            role_id="",  # 日记全局，不带角色（D44）
            day=r.day or (r.created_at or "")[:10],
            locator=f"diary:{r.day or (r.created_at or '')[:10]}#{r.id}",
            revision=1,
            updated_at=r.updated_at or r.created_at or "",
        ))
    new_cursor = rows[-1].created_at if rows else since
    return items, new_cursor


def run_ingest(db: Session, *, full: bool = False) -> dict:
    """一次投喂：对话 + 日记的增量，合并调用一次 memory__ingest，成功后推进游标。

    full=True 忽略游标全量重投（用户手动重建索引用；prism 侧按八格 revision 去重）。
    """
    dlg_cur = _get_cursor(db, "dialogue")
    diary_cur = _get_cursor(db, "diary")

    dlg_items, dlg_new = collect_dialogues(db, None if full else dlg_cur.last_created_at)
    diary_items, diary_new = collect_diaries(db, None if full else diary_cur.last_created_at)

    all_items = dlg_items + diary_items
    if not all_items:
        # 无新增也重攒一次注入快照（D90：跟随投喂时机刷新；首启/演示库靠这里攒出缓存）
        inj = rebuild_injection(db)
        return {"accepted": 0, "dialogue": 0, "diary": 0, "status": "noop",
                "note": "无新增素材", "injection_items": inj["item_count"]}

    result = memory_service.ingest(user_id=UID, items=all_items, compress_llm=True)
    accepted = result.get("accepted", 0)

    # 只有当 provider 接受后才推进游标，失败下次重试（不丢素材）
    now = _now_iso()
    dlg_cur.last_created_at, dlg_cur.last_run_at, dlg_cur.last_count = dlg_new, now, len(dlg_items)
    diary_cur.last_created_at, diary_cur.last_run_at, diary_cur.last_count = diary_new, now, len(diary_items)
    db.commit()

    # 投喂成功后重攒注入文本（D21 v2/D90）：查一次 query 缓存，每轮对话固定注入
    inj = rebuild_injection(db)

    return {
        "accepted": accepted,
        "dialogue": len(dlg_items),
        "diary": len(diary_items),
        "status": result.get("status", "ok"),
        "provider": memory_service.status().get("provider"),
        "injection_items": inj["item_count"],
    }


def cursor_status(db: Session) -> dict:
    out = {}
    for source in ("dialogue", "diary"):
        cur = db.get(IngestCursor, (UID, source))
        out[source] = {
            "last_created_at": cur.last_created_at if cur else None,
            "last_run_at": cur.last_run_at if cur else None,
            "last_count": cur.last_count if cur else 0,
        }
    out["schedule"] = {
        "enabled": settings.MEMORY_INGEST_ENABLED,
        "hour": settings.MEMORY_INGEST_HOUR,
    }
    out["compress_chars"] = settings.MEMORY_COMPRESS_CHARS
    return out
