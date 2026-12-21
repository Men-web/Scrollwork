"""记忆对接唯一入口（D168 同类）：业务代码只调这里，不直接 import 具体 provider。

两条路径共用：
- 路径 A（后端）：投喂 / 攒注入文本 / 扫追问队
- 路径 B（dsh agent）：dsh 作为 MCP client 自己查；本服务负责把记忆工具挂进 dsh 的 MCP 配置

provider 由 MEMORY_PROVIDER 配置选择，reset() 供配置切换后清缓存。
"""
import logging

from app.core.config import settings
from app.providers.memory import MemoryProvider

log = logging.getLogger(__name__)


class MemoryService:
    def __init__(self):
        self._provider: MemoryProvider | None = None

    def _get(self) -> MemoryProvider:
        if self._provider is not None:
            return self._provider
        kind = (settings.MEMORY_PROVIDER or "mcp").lower()
        if kind == "mcp":
            from app.providers.memory_mcp import McpMemoryProvider
            self._provider = McpMemoryProvider()
        else:
            # 未知/已废弃值不静默降级到 mock，明确报错让配置问题暴露
            raise ValueError(f"未知 MEMORY_PROVIDER={kind}，仅支持 mcp")
        return self._provider

    # ---- 路径 A + 路径 B 共用的 MCP 工具调用 ----
    def ingest(self, *, user_id: str, items: list[dict], compress_llm: bool = True) -> dict:
        return self._get().ingest(user_id=user_id, items=items, compress_llm=compress_llm)

    def query(self, *, user_id: str, query: str, top_k: int = 5, role_id: str | None = None,
              include_provenance: bool = False, item_ids: list[str] | None = None,
              day_from: str | None = None, day_to: str | None = None) -> dict:
        return self._get().query(
            user_id=user_id, query=query, top_k=top_k, role_id=role_id,
            include_provenance=include_provenance, item_ids=item_ids,
            day_from=day_from, day_to=day_to,
        )

    def pending(self, *, owner: str, queue: str = "question") -> dict:
        return self._get().pending(owner=owner, queue=queue)

    def status(self) -> dict:
        return self._get().describe()

    def entries(self, *, user_id: str, limit: int = 200, day_from: str | None = None,
                day_to: str | None = None, kind: str | None = None) -> dict:
        return self._get().entries(user_id=user_id, limit=limit, day_from=day_from,
                                   day_to=day_to, kind=kind)

    def dig(self, *, user_id: str, day: str | None = None) -> dict:
        return self._get().dig(user_id=user_id, day=day)

    def act_entry(self, *, user_id: str, action: str, key: str,
                  payload: dict | None = None) -> dict:
        return self._get().act_entry(user_id=user_id, action=action, key=key, payload=payload)

    def reset(self):
        """切配置后重置缓存（设置页改 provider 时调用）。"""
        self._provider = None


memory_service = MemoryService()
