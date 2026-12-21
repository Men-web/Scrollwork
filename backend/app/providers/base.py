"""Provider 抽象：ASR / TTS / Agent 三条可切换链路（D118/D168）。

设计原则（D168）：业务代码只经 agent_service 调 agent，不直接 import 具体实现；
provider 由配置选择，锁版本、升级前回归。统一走真实实现，未配置明确报错。
"""
from abc import ABC, abstractmethod


class AsrProvider(ABC):
    @abstractmethod
    def transcribe(self, audio: bytes, filename: str = "audio.wav") -> str:
        ...


class TtsProvider(ABC):
    @abstractmethod
    def synthesize(self, text: str) -> bytes:
        ...


class AgentProvider(ABC):
    @abstractmethod
    def reply(self, *, session_id: str, messages: list[dict], system_prompt: str,
              max_output_tokens: int | None = None) -> str:
        """给定会话历史 + 当轮 system（4段提示词拼成）→ 回复文本。"""
        ...
