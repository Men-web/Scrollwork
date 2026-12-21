"""访问密码（仅机主本人访问）：PIN 登录 + 签名 cookie。

- ACCESS_PIN 为空时不启用（开发期默认，保持原行为）。
- 登录成功写 HttpOnly cookie，值 = HMAC(PIN, "voice-assistant-auth-v1")；改 PIN 旧 cookie 自动失效。
- 中间件（main.py）：/api/* 且非 /api/auth/* 需要有效 cookie；静态页面与 /health 放行，
  前端负责显示锁屏层，未登录时看不到业务数据。
"""
from __future__ import annotations

import hashlib
import hmac
from typing import Optional

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from app.core.config import settings
from app.core.errors import bad_request

router = APIRouter(prefix="/auth", tags=["访问密码"])

COOKIE_NAME = "va_auth"
COOKIE_MAX_AGE = 30 * 24 * 3600  # 30 天
_MSG = b"voice-assistant-auth-v1"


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
def auth_login(body: LoginIn, response: Response):
    if not auth_enabled():
        return {"ok": True, "enabled": False}
    pin = (body.pin or "").strip()
    if not pin or not hmac.compare_digest(pin, settings.ACCESS_PIN.strip()):
        raise bad_request("访问密码不正确", {"field": "pin"})
    response.set_cookie(
        key=COOKIE_NAME, value=_token(settings.ACCESS_PIN.strip()),
        max_age=COOKIE_MAX_AGE, path="/", httponly=True, samesite="lax",
    )
    return {"ok": True, "enabled": True}


@router.post("/logout")
def auth_logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}
