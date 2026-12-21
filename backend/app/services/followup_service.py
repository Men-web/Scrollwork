"""追问机制（V2 阶段5，D63/D92）：扫 prism pending 追问队 → 建任务 → AI 判断发出。

职责边界：
- 追问信号真物在 prism（pending 第五队"追问"，落盘 md/索引），本项目不碰内部。
- 后端定期扫队列、建宿主侧任务（FollowupTask 记状态）、经 App/设备发出。
- **追问只提供带追问的原文**：prism 给原文（source_text）+ 追问点（topic），
  发出内容直接是原文，不调 AI 生成话术。
- 状态落盘：pending → asked（问过几次）→ answered / expired。

"经 App 发出"的落地：在当前 Web App 形态下 = 往该用户最近会话写一条
Message(role=assistant, kind=trigger)，前端聊天页可见（与 V1 trigger 消息同形态）。
真实设备推送属 V3/V4 设备能力，本阶段以 App 会话消息为发出通道。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import SessionLocal
from app.models import FollowupTask, Message, Session as SessionModel
from app.services.memory_service import memory_service

log = logging.getLogger(__name__)

UID = settings.DEFAULT_USER_ID
QUEUE = "question"  # 第五队"追问"（D92）


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def scan_pending(db: Session, *, owner: str = UID) -> dict:
    """扫 prism pending 追问队，按 signal_id 去重建任务（D63/D92）。"""
    result = memory_service.pending(owner=owner, queue=QUEUE)
    items = result.get("items", []) if isinstance(result, dict) else []
    created = 0
    for it in items:
        sid = str(it.get("signal_id") or "").strip()
        if not sid:
            continue
        exists = db.scalar(select(FollowupTask).where(
            FollowupTask.user_id == owner, FollowupTask.signal_id == sid,
        ).limit(1))
        if exists:
            continue
        # 追问只提供「带追问的原文」：topic 存追问点，wording 存原文（发出即原文直出，不生成话术）
        db.add(FollowupTask(
            user_id=owner, signal_id=sid,
            topic=str(it.get("topic") or "").strip(),
            wording=str(it.get("source_text") or "").strip() or None,
            status="pending", asked_count=0,
            role_id=it.get("role_id") or None,
        ))
        created += 1
    db.commit()
    return {"scanned": len(items), "created": created, "queue": QUEUE}


def _pick_session(db: Session, owner: str, task: FollowupTask) -> SessionModel:
    """选发出通道：优先任务已记的会话，否则该用户最近会话，没有就建一个追问会话。"""
    if task.session_id:
        sess = db.get(SessionModel, task.session_id)
        if sess and sess.user_id == owner:
            return sess
    sess = db.scalar(select(SessionModel).where(SessionModel.user_id == owner).order_by(
        SessionModel.updated_at.desc()).limit(1))
    if sess is None:
        # role_id 不写入会话外键：追问信号的 role_id 是标签，不是 roles 表 id，
        # 写了会触发外键失败；人设标签保留在 FollowupTask 上。
        sess = SessionModel(user_id=owner, name="追问")
        db.add(sess)
        db.flush()
    return sess


def _compose_wording(task: FollowupTask) -> tuple[bool, str]:
    """追问只提供「带追问的原文」：发出内容 = 原文，不调 AI 生成话术。

    wording 在建任务时已存原文（prism 追问信号的 source_text）；
    旧任务 wording 为空时退回 topic（追问点）。时机判断移交前端/人工，链路不做 AI 措辞。
    """
    text = (task.wording or "").strip() or (task.topic or "").strip()
    return True, text


def emit_due(db: Session, *, owner: str = UID, force: bool = False) -> dict:
    """对 pending 任务逐个判断时机并发出；force=True 忽略 emit 判断（手动测试用）。

    发出 = 往会话写一条 assistant/trigger 消息（App 可见），状态 asked、asked_count+1。
    达到 FOLLOWUP_MAX_ASKS 仍未答的转 expired，不再发出。
    """
    rows = list(db.scalars(select(FollowupTask).where(
        FollowupTask.user_id == owner, FollowupTask.status == "pending",
    )).all())
    emitted, skipped, expired = [], 0, 0
    for task in rows:
        if task.asked_count >= settings.FOLLOWUP_MAX_ASKS:
            task.status = "expired"
            task.expired_at = _now()
            expired += 1
            continue
        emit, wording = _compose_wording(task)
        if not emit and not force:
            skipped += 1
            continue
        sess = _pick_session(db, owner, task)
        db.add(Message(
            session_id=sess.id, user_id=owner, role="assistant",
            content=wording, role_id=task.role_id,
            terminal="app", kind="trigger",
        ))
        task.status = "asked"
        task.asked_count += 1
        task.wording = wording
        task.session_id = sess.id
        task.asked_at = _now()
        emitted.append({"signal_id": task.signal_id, "wording": wording,
                        "source_text": wording, "session_id": sess.id})
    db.commit()
    return {"emitted": emitted, "skipped": skipped, "expired": expired}


def mark_answered(db: Session, task_id: str, *, owner: str = UID) -> dict:
    """用户已答：asked → answered。"""
    task = db.get(FollowupTask, task_id)
    if not task or task.user_id != owner:
        return {"ok": False, "reason": "not_found"}
    if task.status == "asked":
        task.status = "answered"
        db.commit()
    return {"ok": True, "status": task.status}


def expire_stale(db: Session, *, owner: str = UID) -> dict:
    """超期未答：asked/pending 超过 FOLLOWUP_EXPIRE_DAYS 天转 expired。"""
    cutoff = (datetime.now(timezone.utc) - timedelta(days=settings.FOLLOWUP_EXPIRE_DAYS)).isoformat()
    n = 0
    for task in db.scalars(select(FollowupTask).where(
        FollowupTask.user_id == owner, FollowupTask.status.in_(["pending", "asked"]),
    )).all():
        base = task.asked_at or task.created_at
        if base and base < cutoff:
            task.status = "expired"
            task.expired_at = _now()
            n += 1
    db.commit()
    return {"expired": n}


def followup_status(db: Session, *, owner: str = UID) -> dict:
    """前端展示：各状态计数 + 任务明细。"""
    rows = list(db.scalars(select(FollowupTask).where(
        FollowupTask.user_id == owner,
    ).order_by(FollowupTask.created_at.desc())).all())
    counts = {s: 0 for s in ("pending", "asked", "answered", "expired")}
    for t in rows:
        counts[t.status] = counts.get(t.status, 0) + 1
    return {
        "enabled": settings.FOLLOWUP_ENABLED,
        "scan_minutes": settings.FOLLOWUP_SCAN_MINUTES,
        "max_asks": settings.FOLLOWUP_MAX_ASKS,
        "expire_days": settings.FOLLOWUP_EXPIRE_DAYS,
        "counts": counts,
        "tasks": [{
            "id": t.id, "signal_id": t.signal_id, "topic": t.topic, "status": t.status,
            "asked_count": t.asked_count, "wording": t.wording,
            "source_text": t.wording or "",  # 带追问的原文（发出即原文）
            "session_id": t.session_id, "role_id": t.role_id,
            "created_at": t.created_at, "asked_at": t.asked_at,
        } for t in rows],
    }


def run_scan_once(db: Session | None = None, *, owner: str = UID) -> dict:
    """供定时器/手动调用的一次完整扫描：扫队列 → 建任务 → 判断发出 → 清过期。"""
    own = db is None
    session = db or SessionLocal()
    try:
        scanned = scan_pending(session, owner=owner)
        expired_stale = expire_stale(session, owner=owner)
        emitted = emit_due(session, owner=owner)
        return {"scan": scanned, "expire": expired_stale, "emit": emitted}
    finally:
        if own:
            session.close()
