"""agent 唯一入口（D168）：业务代码只调这里，不直接 import 具体 provider。

dsh 形态已核实（2026-12-15）：官方 deepseek-harness-sdk 是 stdio JSON-RPC 子进程 SDK，
必须显式传 dsh_home；session_id 复用持久会话。这里把 system（4段提示词）经 run 的
注入口传入。若装的 SDK 版本不支持该注入参数，则降级为把 system 作为首轮 user 上下文。
所有 dsh 内部行为都不硬依赖（D168 不赌内部行为）。
"""
import logging

from app.core.config import settings
from app.providers.base import AgentProvider
from app.services.prompt_composer import build_system_prompt, compose_system  # noqa: F401  兼容旧 import

log = logging.getLogger(__name__)


class AgentService:
    def __init__(self):
        self._provider: AgentProvider | None = None

    def _get_provider(self) -> AgentProvider:
        if self._provider is not None:
            return self._provider
        kind = (settings.AGENT_PROVIDER or "openai_compatible").lower()
        if kind == "dsh":
            from app.providers.dsh import DshAgent
            self._provider = DshAgent()
            return self._provider
        if kind in ("openai_compatible", "openai", ""):
            from app.providers.openai_agent import OpenAiCompatibleAgent
            self._provider = OpenAiCompatibleAgent()
            return self._provider
        # 未知值不静默降级到 mock，明确报错让配置问题暴露
        raise ValueError(f"未知 AGENT_PROVIDER={kind}，仅支持 openai_compatible | dsh")

    def reply(self, *, session_id: str, messages: list[dict], system_prompt: str,
              max_output_tokens: int | None = None) -> str:
        return self._get_provider().reply(
            session_id=session_id, messages=messages,
            system_prompt=system_prompt, max_output_tokens=max_output_tokens,
        )

    def reset(self):
        """切 provider 配置后重置缓存（配置页改 provider 时调用）。"""
        self._provider = None


agent_service = AgentService()
