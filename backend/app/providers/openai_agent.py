"""真实 Agent provider：OpenAI 兼容 /chat/completions。

复用「记忆内核」已填好的 deepseek 配置（PRISM_LLM_*）——同一套 base_url/key/model，
聊天与追问话术都走真实模型，不再有 mock 兜底。未配置端点/模型时明确报错，不静默降级。
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from app.core.config import settings
from app.providers.base import AgentProvider


class AgentNotConfigured(RuntimeError):
    """真实 agent 未配好端点/模型/key。"""


class AgentCallError(RuntimeError):
    """模型请求失败（含响应体，便于诊断模型名/余额等问题）。"""


class OpenAiCompatibleAgent(AgentProvider):
    """OpenAI 兼容聊天模型。会话历史 + 当轮 system → 回复文本。"""

    def __init__(self):
        self.base_url = (settings.PRISM_LLM_BASE_URL or "").rstrip("/")
        self.api_key = settings.PRISM_LLM_API_KEY or ""
        self.model = settings.PRISM_LLM_MODEL or ""
        self.timeout = int(settings.PRISM_LLM_TIMEOUT or 120)

    def _check(self):
        missing = []
        if not self.base_url:
            missing.append("base_url")
        if not self.model:
            missing.append("model")
        if not self.api_key:
            missing.append("api_key")
        if missing:
            raise AgentNotConfigured(
                "真实 Agent 未配置：" + "、".join(missing)
                + "。请到「设置 → 记忆内核」填 Base URL / 模型 / API Key。"
            )

    def reply(self, *, session_id: str, messages: list[dict], system_prompt: str,
              max_output_tokens: int | None = None) -> str:
        self._check()
        payload_msgs = []
        if system_prompt:
            payload_msgs.append({"role": "system", "content": system_prompt})
        for m in messages:
            role = m.get("role")
            if role not in ("user", "assistant", "system"):
                role = "user"
            payload_msgs.append({"role": role, "content": str(m.get("content", ""))})
        body = {"model": self.model, "messages": payload_msgs, "stream": False}
        if max_output_tokens:
            body["max_tokens"] = int(max_output_tokens)
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
            except Exception:
                pass
            raise AgentCallError(
                f"模型请求失败 HTTP {exc.code}" + (f": {detail}" if detail else "")
            ) from exc
        except Exception as exc:  # noqa: BLE001 - 网络异常统一包装
            raise AgentCallError(f"模型请求失败: {type(exc).__name__}: {exc}") from exc
        try:
            parsed = json.loads(raw)
            return str(parsed["choices"][0]["message"]["content"] or "")
        except Exception as exc:  # noqa: BLE001
            raise AgentCallError(f"模型响应解析失败: {type(exc).__name__}: {raw[:300]}") from exc
