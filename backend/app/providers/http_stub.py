"""OpenAI-compatible ASR/TTS 占位实现：留好配置口子（D118），真实端点填 .env 即接。

当前给出清晰的可运行骨架；未配置端点时抛明确错误，不静默 fallback 到 mock。
"""
from app.core.config import settings
from app.providers.base import AsrProvider, TtsProvider


class OpenAiCompatibleAsr(AsrProvider):
    def transcribe(self, audio: bytes, filename: str = "audio.wav") -> str:
        if not settings.ASR_ENDPOINT:
            raise RuntimeError("ASR_PROVIDER=openai_compatible 但未配置 ASR_ENDPOINT")
        import httpx
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                settings.ASR_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.ASR_API_KEY}"} if settings.ASR_API_KEY else {},
                files={"file": (filename, audio)},
                data={"model": "whisper-1"},
            )
            resp.raise_for_status()
            return resp.json().get("text", "")


class OpenAiCompatibleTts(TtsProvider):
    def synthesize(self, text: str) -> bytes:
        if not settings.TTS_ENDPOINT:
            raise RuntimeError("TTS_PROVIDER=openai_compatible 但未配置 TTS_ENDPOINT")
        import httpx
        with httpx.Client(timeout=30) as client:
            resp = client.post(
                settings.TTS_ENDPOINT,
                headers={"Authorization": f"Bearer {settings.TTS_API_KEY}"} if settings.TTS_API_KEY else {},
                json={"model": "gtts", "input": text, "voice": "alloy"},
            )
            resp.raise_for_status()
            return resp.content
