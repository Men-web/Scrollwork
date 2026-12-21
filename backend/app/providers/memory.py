"""记忆系统 MCP 对接层（V2 阶段1，D04/D17/D03）。

职责分界（重要）：
- 记忆系统内部（挖掘/检索/存储）= 用户单独做的独立件（prism），本项目不碰。
- 本项目这里只做「MCP client 对接」：把 echo 侧的投喂/召回请求转成 MCP 工具调用。
- 两条路径共用本层：路径 A = 后端（投喂 + 攒注入）；路径 B = dsh agent（主动检索）。

D118 模式：抽象基类 + mcp 实现，业务代码只经 memory_service。

工具签名严格对齐 docs/03-记忆接口.md：
- memory__ingest(user_id, items, compress_llm?) -> {accepted, status}
  item 的八格输入合同（D91）：text/kind/speaker/role_id/day/locator/revision/updated_at
- memory__query(user_id, query, top_k, role_id, include_provenance?, item_ids?, day_from?, day_to?)
  -> {items:[...]}
- pending(owner) -> 第五队"追问"（阶段5用，本阶段只留签名占位）
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class MemoryProvider(ABC):
    """记忆 MCP client 抽象。方法名对齐 MCP 工具名（去前缀便于阅读）。"""

    @abstractmethod
    def ingest(self, *, user_id: str, items: list[dict], compress_llm: bool = True) -> dict:
        """投喂。items 每项即八格合同的一条；compress_llm 表示 LLM 侧是否已由后端压缩。"""
        ...

    @abstractmethod
    def query(self, *, user_id: str, query: str, top_k: int = 5, role_id: str | None = None,
              include_provenance: bool = False, item_ids: list[str] | None = None,
              day_from: str | None = None, day_to: str | None = None) -> dict:
        """检索。出处默认不返回；role_id 影响检索行为；day_from/day_to 透传。"""
        ...

    @abstractmethod
    def pending(self, *, owner: str, queue: str = "question") -> dict:
        """扫 pending 队列（阶段5追问用）。queue 默认追问队。"""
        ...

    @abstractmethod
    def describe(self) -> dict:
        """自述：provider 类型 + 连接位，供 /api/memory/status 展示。"""
        ...

    # ---- 可视化/挖掘（基类默认空实现，mcp 覆盖走 prism）----
    def entries(self, *, user_id: str, limit: int = 200, day_from: str | None = None,
                day_to: str | None = None, kind: str | None = None) -> dict:
        return {"items": [], "status": {"entries": 0, "raw": 0, "digested": 0},
                "note": "当前 provider 不支持条目盘点"}

    def dig(self, *, user_id: str, day: str | None = None) -> dict:
        return {"status": "noop", "created": 0, "note": "当前 provider 不支持手动挖掘"}

    def act_entry(self, *, user_id: str, action: str, key: str,
                  payload: dict | None = None) -> dict:
        return {"status": "noop", "note": "当前 provider 不支持条目动作"}


# ---- 八格合同字段（D91）：构造投喂条目时统一走这里，避免各调用方字段漂移 ----
EIGHT_SLOTS = ("text", "kind", "speaker", "role_id", "day", "locator", "revision", "updated_at")


def make_item(*, text: str, kind: str, speaker: str = "", role_id: str | None = None,
              day: str | None = None, locator: str | None = None,
              revision: int = 1, updated_at: str | None = None) -> dict:
    """按八格合同造一条投喂原料。日记类 role_id 留空（D44）；对话类带 role_id（D43）。"""
    return {
        "text": text,
        "kind": kind,              # dialogue_device | dialogue_agent | diary
        "speaker": speaker,        # user | assistant
        "role_id": role_id or "",
        "day": day or "",
        "locator": locator or "",  # 如 diary:2026-12-09#1
        "revision": revision,
        "updated_at": updated_at or "",
    }
