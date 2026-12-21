"""被动注入文本攒取（V2 阶段3，D21 v2/D90）。

口径：
- 投喂/更新后调一次 memory__query 攒成文本缓存，每轮对话固定注入（不依赖 prism get_context）。
- 攒的是检索快照，可能随攒的时点变化，非严格固定——用户已接受（D90）。
- 不带 role_id（全局共享记忆，所有 agent 平等 D42）；不带出处（默认关 D87 v2）。
- 侧重近期（D86/D87）：给 query 传近期时间条件，具体算法归 prism（本项目不碰）。
- 攒的时机跟随投喂（手动 + 每日定时），由 ingest_service.run_ingest 调用 rebuild。
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import MemoryInjection
from app.services.memory_service import memory_service

UID = settings.DEFAULT_USER_ID

KIND_LABEL = {
    "diary": "日记",
    "dialogue_device": "设备对话",
    "dialogue_agent": "助理对话",
}


def _recent_from() -> str:
    """近期起点（D86）：默认最近 30 天；prism 内部实现侧重。"""
    return (date.today() - timedelta(days=30)).isoformat()


def _format(items: list[dict]) -> str:
    """把检索结果拼成给 LLM 的注入文本块。简洁、带日期与来源，不给出处（默认关）。"""
    if not items:
        return ""
    lines = []
    for it in items:
        day = (it.get("day") or "")[:10]
        kind = KIND_LABEL.get(it.get("kind", ""), "记忆")
        text = (it.get("text") or "").strip().replace("\n", " ")
        if not text:
            continue
        head = f"[{day}·{kind}]" if day else f"[{kind}]"
        lines.append(f"- {head} {text}")
    if not lines:
        return ""
    return "以下是关于用户的长期记忆（检索快照，供参考）：\n" + "\n".join(lines)


def rebuild_injection(db: Session, *, query: str = "", top_k: int | None = None) -> dict:
    """查一次记忆系统，攒成注入文本覆盖缓存。投喂后调用。"""
    k = top_k if top_k is not None else settings.MEMORY_INJECTION_TOP_K
    result = memory_service.query(
        user_id=UID, query=query, top_k=k,
        day_from=_recent_from(),  # 侧重近期（D86/D87），透传非新算法
        include_provenance=False,  # 出处默认不带（D87 v2）
    )
    items = result.get("items", [])
    text = _format(items)

    row = db.get(MemoryInjection, UID)
    if row is None:
        row = MemoryInjection(user_id=UID)
        db.add(row)
    row.text = text
    row.item_count = len(items)
    row.query_used = query
    row.built_at = datetime.now(timezone.utc).isoformat()
    db.commit()
    return {"built": True, "item_count": len(items), "chars": len(text), "built_at": row.built_at}


def get_injection_text(db: Session) -> str:
    """每轮对话取缓存文本。未启用/未攒过返回空串。"""
    if not settings.MEMORY_INJECTION_ENABLED:
        return ""
    row = db.get(MemoryInjection, UID)
    return row.text if row else ""


def injection_status(db: Session) -> dict:
    row = db.get(MemoryInjection, UID)
    return {
        "enabled": settings.MEMORY_INJECTION_ENABLED,
        "top_k": settings.MEMORY_INJECTION_TOP_K,
        "item_count": row.item_count if row else 0,
        "chars": len(row.text) if row else 0,
        "built_at": row.built_at if row else None,
        "text": row.text if row else "",
    }
