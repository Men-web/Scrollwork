"""每日定时投喂（D20）：到点调 ingest_service.run_ingest，不唤醒 dsh（D19）。

- 用独立 SessionLocal，不走请求 db；单实例进程内定时器，幂等靠 IngestCursor。
- 开关 MEMORY_INGEST_ENABLED / 小时 MEMORY_INGEST_HOUR 全来自配置。
- 启动即算距下次目标时刻的秒数，之后每 24h 一次；失败只记日志、不影响主服务。
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from app.core.config import settings
from app.db import SessionLocal
from app.services.ingest_service import run_ingest

log = logging.getLogger(__name__)

_task: asyncio.Task | None = None


def _seconds_until(hour: int) -> float:
    now = datetime.now()
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def _loop():
    while True:
        wait = _seconds_until(settings.MEMORY_INGEST_HOUR)
        log.info("下次定时投喂：%.1f 小时后", wait / 3600)
        await asyncio.sleep(wait)
        try:
            with SessionLocal() as db:
                result = run_ingest(db)
            log.info("定时投喂完成：%s", result)
        except Exception:  # 定时失败不影响主服务，不吞到不可见
            log.exception("定时投喂失败")


def start():
    global _task
    if _task is not None or not settings.MEMORY_INGEST_ENABLED:
        return
    _task = asyncio.create_task(_loop())
    log.info("定时投喂已启动（每日 %02d:00）", settings.MEMORY_INGEST_HOUR)


def stop():
    global _task
    if _task is not None:
        _task.cancel()
        _task = None
