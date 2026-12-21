"""访问密码（仅机主本人访问）：PIN 登录 + 签名 cookie。

- ACCESS_PIN 为空时不启用（开发期默认，保持原行为）。
- 登录成功写 HttpOnly cookie，值 = HMAC(PIN, "voice-assistant-auth-v1")；改 PIN 旧 cookie 自动失效。
- 中间件（main.py）：/api/* 且非 /api/auth/* 需要有效 cookie；静态页面与 /health 放行，
  前端负责显示锁屏层，未登录时看不到业务数据。
"""
from __future__ import annotations

import hashlib
import hmac
import time
from typing import Optional

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.core.config import settings
from app.core.errors import ApiError, bad_request

router = APIRouter(prefix="/auth", tags=["访问密码"])

COOKIE_NAME = "va_auth"
COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 天
_MSG = b"voice-assistant-auth-v1"

# 登录限流：同一来源 10 分钟内错 5 次 → 锁 10 分钟
MAX_FAILS = 5
FAIL_WINDOW = 10 * 60
LOCK_SECONDS = 10 * 60
_fails: dict[str, list[float]] = {}
_locked: dict[str, float] = {}


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _is_https(request: Request) -> bool:
    if request.url.scheme == "https":
        return True
    proto = request.headers.get("x-forwarded-proto", "")
    return proto.split(",")[0].strip().lower() == "https"


def _retry_after(key: str, now: float) -> int:
    until = _locked.get(key, 0)
    return max(0, int(until - now) + 1) if until > now else 0


def _too_many(retry: int) -> ApiError:
    mins = max(1, (retry + 59) // 60)
    return ApiError(429, "TOO_MANY_ATTEMPTS", f"尝试次数过多，请 {mins} 分钟后再试", {"retry_after": retry})


def _prune(now: float) -> None:
    for k in list(_fails):
        arr = [t for t in _fails[k] if now - t < FAIL_WINDOW]
        if arr:
            _fails[k] = arr
        else:
            _fails.pop(k, None)
    for k, until in list(_locked.items()):
        if until <= now:
            _locked.pop(k, None)


def _token(pin: str) -> str:
    return hmac.new(pin.encode("utf-8"), _MSG, hashlib.sha256).hexdigest()[:40]


def auth_enabled() -> bool:
    return bool((settings.ACCESS_PIN or "").strip())


def is_authed(request: Request) -> bool:
    """已登录：未启用密码 或 cookie 匹配当前 PIN。"""
    if not auth_enabled():
        return True
    got = request.cookies.get(COOKIE_NAME, "")
    return bool(got) and hmac.compare_digest(got, _token(settings.ACCESS_PIN.strip()))


class LoginIn(BaseModel):
    pin: str


@router.get("/status")
def auth_status(request: Request):
    return {"enabled": auth_enabled(), "authed": is_authed(request)}


@router.post("/login")
def auth_login(body: LoginIn, request: Request, response: Response):
    if not auth_enabled():
        return {"ok": True, "enabled": False}
    key = _client_key(request)
    now = time.time()
    _prune(now)
    retry = _retry_after(key, now)
    if retry:
        raise _too_many(retry)

    pin = (body.pin or "").strip()
    if not pin or not hmac.compare_digest(pin, settings.ACCESS_PIN.strip()):
        arr = [t for t in _fails.get(key, []) if now - t < FAIL_WINDOW]
        arr.append(now)
        left = MAX_FAILS - len(arr)
        if left <= 0:
            _fails.pop(key, None)
            _locked[key] = now + LOCK_SECONDS
            raise _too_many(LOCK_SECONDS)
        _fails[key] = arr
        raise bad_request("访问密码不正确", {"field": "pin", "remaining": left})

    _fails.pop(key, None)
    _locked.pop(key, None)
    response.set_cookie(
        key=COOKIE_NAME, value=_token(settings.ACCESS_PIN.strip()),
        max_age=COOKIE_MAX_AGE, path="/", httponly=True, samesite="lax",
        secure=_is_https(request),
    )
    return {"ok": True, "enabled": True}


@router.post("/logout")
def auth_logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}
