"""真实记忆 provider：作为 MCP client 连 prism 的 MCP server（stdio）。

D17：以 MCP 协议对接，不写手写 HTTP 客户端。
D168 同类口径：锁 mcp SDK，未安装/未配置时明确报错，不静默降级。

MCP 工具名映射（server 侧即 prism 实现，本项目只按契约调用）：
- memory__ingest / memory__query / pending
stdio 命令来自 settings.MEMORY_MCP_COMMAND + MEMORY_MCP_ARGS。
"""
from __future__ import annotations

import asyncio
import os
import shlex

from app.core.config import settings
from app.providers.memory import MemoryProvider

# 锁版本：与 prism 对接的 MCP SDK
_MCP_PIN = "mcp>=1.0.0"


class McpMemoryProvider(MemoryProvider):
    def __init__(self):
        if not settings.MEMORY_MCP_COMMAND:
            raise RuntimeError(
                "MEMORY_PROVIDER=mcp 但未配置 MEMORY_MCP_COMMAND（prism MCP server 的启动命令）。"
            )
        self._command = settings.MEMORY_MCP_COMMAND
        self._args = shlex.split(settings.MEMORY_MCP_ARGS or "")
        self._timeout = settings.MEMORY_MCP_TIMEOUT
        try:
            import mcp  # noqa: F401  仅探测是否安装
        except ImportError as exc:
            raise RuntimeError(
                f"MEMORY_PROVIDER=mcp 但未安装 mcp SDK。请 pip install '{_MCP_PIN}'。"
            ) from exc

    def _call(self, tool: str, arguments: dict) -> dict:
        """开一个短连接调一次工具。stdio server 无状态，逐次新建 session 最稳。"""
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run():
            # 前端保存的 prism 配置要传给 stdio 子进程；pydantic 读 .env 不会注入 os.environ，
            # 所以这里显式拼一份 env，密钥只进子进程、不落日志。
            env = dict(os.environ)
            if settings.PRISM_HOME:
                home = settings.PRISM_HOME.rstrip("/\\")
                env["PYTHONPATH"] = home + os.pathsep + env.get("PYTHONPATH", "") if env.get("PYTHONPATH") else home
            for key in (
                "PRISM_LLM_BASE_URL", "PRISM_LLM_API_KEY", "PRISM_LLM_MODEL",
                "PRISM_LLM_TIMEOUT", "PRISM_DATA_DIR",
            ):
                val = getattr(settings, key, "")
                if val:
                    env[key] = str(val)
            # 前端保存的提示词落盘文件：存在则指向它，未保存则 prism 用内置默认
            from app.services.prism_prompt_service import get_prompt_path
            for env_key, prompt_key in (
                ("PRISM_LLM_PROMPT", "dig"),
                ("PRISM_JUDGE_PROMPT", "judge"),
            ):
                p = get_prompt_path(prompt_key)
                if p:
                    env[env_key] = str(p)
            params = StdioServerParameters(command=self._command, args=self._args, env=env)
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool, arguments)
                    # mcp 的 call_tool 返回 CallToolResult，content 为 ContentBlock 列表
                    parts = []
                    for block in getattr(result, "content", []) or []:
                        text = getattr(block, "text", None)
                        if text:
                            parts.append(text)
                    import json
                    joined = "\n".join(parts)
                    try:
                        return json.loads(joined)
                    except Exception:
                        return {"raw": joined}

        async def with_timeout():
            return await asyncio.wait_for(run(), timeout=self._timeout)

        try:
            # 本方法是同步的：必须用 asyncio.run 真正驱动协程，
            # 直接调 asyncio.wait_for 只会得到未执行的 coroutine（FastAPI 会 500）。
            return asyncio.run(with_timeout())
        except asyncio.TimeoutError as exc:
            raise RuntimeError(f"记忆 MCP 工具 {tool} 调用超时（{self._timeout}s）") from exc

    def ingest(self, *, user_id: str, items: list[dict], compress_llm: bool = True) -> dict:
        return self._call("memory__ingest", {
            "user_id": user_id, "items": items, "compress_llm": compress_llm,
        })

    def query(self, *, user_id: str, query: str, top_k: int = 5, role_id: str | None = None,
              include_provenance: bool = False, item_ids: list[str] | None = None,
              day_from: str | None = None, day_to: str | None = None) -> dict:
        args = {
            "user_id": user_id, "query": query, "top_k": top_k,
            "include_provenance": include_provenance,
        }
        if role_id is not None:
            args["role_id"] = role_id
        if item_ids is not None:
            args["item_ids"] = item_ids
        if day_from is not None:
            args["day_from"] = day_from
        if day_to is not None:
            args["day_to"] = day_to
        return self._call("memory__query", args)

    def pending(self, *, owner: str, queue: str = "question") -> dict:
        return self._call("pending", {"owner": owner, "queue": queue})

    def entries(self, *, user_id: str, limit: int = 200, day_from: str | None = None,
                day_to: str | None = None, kind: str | None = None) -> dict:
        args = {"user_id": user_id, "limit": limit}
        if day_from is not None:
            args["day_from"] = day_from
        if day_to is not None:
            args["day_to"] = day_to
        if kind is not None:
            args["kind"] = kind
        return self._call("memory__entries", args)

    def dig(self, *, user_id: str, day: str | None = None) -> dict:
        args = {"user_id": user_id}
        if day is not None:
            args["day"] = day
        return self._call("memory__dig", args)

    def act_entry(self, *, user_id: str, action: str, key: str,
                  payload: dict | None = None) -> dict:
        return self._call("memory__act", {
            "user_id": user_id, "action": action, "key": key, "payload": payload or {},
        })

    def describe(self) -> dict:
        return {
            "provider": "mcp",
            "command": self._command,
            "args": self._args,
            "timeout": self._timeout,
            "mode": "stdio",
        }
