"""追问扫描定时器（D63）：定期调 followup_service.run_scan_once。

- 独立 SessionLocal，不走请求 db；单实例进程内定时器。
- 间隔 FOLLOWUP_SCAN_MINUTES 来自配置；开关 FOLLOWUP_ENABLED。
- 失败只记日志、不影响主服务（与投喂定时器同口径）。
"""
from __future__ import annotations

import asyncio
import logging

from app.core.config import settings
from app.services.followup_service import run_scan_once

log = logging.getLogger(__name__)

_task: asyncio.Task | None = None


async def _loop():
    while True:
        await asyncio.sleep(settings.FOLLOWUP_SCAN_MINUTES * 60)
        try:
            result = run_scan_once()
            log.info("追问扫描完成：%s", result)
        except Exception:
            log.exception("追问扫描失败")


def start():
    global _task
    if _task is not None or not settings.FOLLOWUP_ENABLED:
        return
    _task = asyncio.create_task(_loop())
    log.info("追问扫描已启动（每 %d 分钟）", settings.FOLLOWUP_SCAN_MINUTES)


def stop():
    global _task
    if _task is not None:
        _task.cancel()
        _task = None
