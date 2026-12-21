"""dsh provider（可选，锁版本）。依赖 deepseek-harness-sdk，未安装时明确报错、不静默。

官方事实（2026-12-15 核实）：
- pip install deepseek-harness-sdk；from deepseek_harness import DeepSeekHarness
- 子进程 SDK，必须显式 dsh_home（不会读 ~/.dsh）
- harness.run(text, session_id=...) 复用持久会话；resume_session(id) 恢复历史
- 关闭会话日志上传：profile patch 设 session-log-deepseek.enabled=false
"""
import logging
from pathlib import Path

from app.core.config import settings
from app.providers.base import AgentProvider

log = logging.getLogger(__name__)


class DshAgent(AgentProvider):
    def __init__(self):
        try:
            from deepseek_harness import DeepSeekHarness  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "AGENT_PROVIDER=dsh 但未安装 deepseek-harness-sdk。"
                "请 pip install deepseek-harness-sdk==0.2.3a3（锁版本，D168）。"
            ) from exc
        self._Cls = DeepSeekHarness

        dsh_home = Path(settings.DSH_HOME)
        if not dsh_home.is_absolute():
            dsh_home = Path(__file__).resolve().parents[1] / dsh_home
        dsh_home.mkdir(parents=True, exist_ok=True)
        self._home = str(dsh_home)
        self._configure_profile()
        self._attach_memory_mcp()

    def _attach_memory_mcp(self):
        """路径 B：把记忆 MCP 挂进 dsh 子进程，让 agent 能主动调 memory__query（V2 阶段1，D17）。

        不赌 SDK 内部配置格式（D168）：补丁块由部署方经 MEMORY_DSH_MCP_PATCH 原样提供，
        且需 MEMORY_DSH_ATTACH=true 才写。格式不满足时 dsh 自己会报错，本项目不猜。
        mock 模式下不走这里（DshAgent 根本不实例化），阶段1 用 memory_api 直连验证契约。
        """
        if not settings.MEMORY_DSH_ATTACH or not settings.MEMORY_DSH_MCP_PATCH.strip():
            return
        profile_dir = Path(self._home) / "profiles" / settings.DSH_PROFILE
        profile_dir.mkdir(parents=True, exist_ok=True)
        patch = profile_dir / "cordis.patch.yml"
        content = patch.read_text(encoding="utf-8") if patch.exists() else ""
        block = settings.MEMORY_DSH_MCP_PATCH.strip()
        marker = "memory-mcp"
        if marker not in content:
            patch.write_text(content + ("\n\n" if content else "") + block + "\n", encoding="utf-8")
            log.info("已写入记忆 MCP 挂载补丁（路径 B）")

    def _configure_profile(self):
        """写 profile patch 关闭默认日志上传（隐私）。不改 dsh 源码。"""
        if not settings.DSH_DISABLE_SESSION_LOG:
            return
        profile_dir = Path(self._home) / "profiles" / settings.DSH_PROFILE
        profile_dir.mkdir(parents=True, exist_ok=True)
        patch = profile_dir / "cordis.patch.yml"
        content = patch.read_text(encoding="utf-8") if patch.exists() else ""
        block = "- id: session-log-deepseek\n  config:\n    enabled: false\n"
        if "session-log-deepseek" not in content:
            patch.write_text(content + ("\n" if content else "") + block, encoding="utf-8")
            log.info("已写入 profile patch 关闭会话日志上传")

    def reply(self, *, session_id: str, messages: list[dict], system_prompt: str,
              max_output_tokens: int | None = None) -> str:
        kwargs = dict(
            dsh_home=self._home,
            cwd=str(Path(self._home).parent),
            provider=settings.DSH_PROVIDER_NAME,
            model=settings.DSH_MODEL,
        )
        if settings.DEEPSEEK_BASE_URL:
            kwargs["base_url"] = settings.DEEPSEEK_BASE_URL
        if settings.DEEPSEEK_API_KEY:
            kwargs["api_key"] = settings.DEEPSEEK_API_KEY
        if max_output_tokens:
            kwargs["max_tokens"] = max_output_tokens

        last_user = ""
        for m in reversed(messages):
            if m.get("role") == "user":
                last_user = m.get("content", "")
                break
        # 把 4 段提示词作为当轮上下文前缀；system 注入能力随 SDK 版本差异，
        # 这里用"上下文前置"的稳妥写法，不赌 run() 的 system 参数是否存在。
        text = f"{system_prompt}\n\n---\n\n用户：{last_user}" if system_prompt else last_user

        with self._Cls(**kwargs) as harness:
            result = harness.run(text, session_id=session_id)
        return getattr(result, "final_response", "") or str(result)
