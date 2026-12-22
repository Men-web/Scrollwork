"""集中配置：全部来自 .env，业务代码只读 settings，不散落 os.getenv。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[2] / ".env"),  # app/core/config.py -> backend/.env
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # 服务
    APP_NAME: str = "Scrollwork"
    APP_VERSION: str = "1.0.0"
    API_PREFIX: str = "/api"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # 数据
    DB_URL: str = "sqlite:///./data/app.db"
    DEFAULT_USER_ID: str = "u_local"
    UPLOAD_DIR: str = "./uploads"
    MAX_UPLOAD_MB: int = 20

    # provider（无 mock：未配置真实端点则明确报错）
    TEXT_EXTRACT_PROVIDER: str = "builtin"
    ASR_PROVIDER: str = "openai_compatible"
    TTS_PROVIDER: str = "openai_compatible"
    ASR_ENDPOINT: str = ""
    TTS_ENDPOINT: str = ""
    ASR_API_KEY: str = ""
    TTS_API_KEY: str = ""

    # agent（openai_compatible 复用 PRISM_LLM_*，或 dsh）
    AGENT_PROVIDER: str = "openai_compatible"
    DSH_HOME: str = "./.dsh_home"
    DSH_PROFILE: str = "sdk"
    DSH_MODEL: str = "deepseek-v4-flash"
    DSH_PROVIDER_NAME: str = "deepseek-official"
    DEEPSEEK_BASE_URL: str = ""
    DEEPSEEK_API_KEY: str = ""
    DSH_DISABLE_SESSION_LOG: bool = True

    # ===== 记忆系统（V2，D04/D17：独立通用件，本项目只做 MCP 对接）=====
    # 真实内核 mcp（已无 mock 实现）。
    MEMORY_PROVIDER: str = "mcp"
    # 真实模式：prism MCP server 的 stdio 启动命令与参数（args 用空格分隔）
    MEMORY_MCP_COMMAND: str = ""
    MEMORY_MCP_ARGS: str = ""
    MEMORY_MCP_TIMEOUT: int = 30
    # dsh 子进程挂载记忆 MCP：补丁块由部署方按真实 dsh 格式填写，为空则不写（不赌 SDK 内部格式，D168）
    MEMORY_DSH_ATTACH: bool = False
    MEMORY_DSH_MCP_PATCH: str = ""
    # 投喂（D20）：定时每日 hour 点；LLM 侧超长确定性截取阈值（不调 LLM，D19/D73）
    MEMORY_INGEST_ENABLED: bool = True
    MEMORY_INGEST_HOUR: int = 3
    MEMORY_COMPRESS_CHARS: int = 600
    # 被动注入（D21 v2/D90）：注入文本取多少条近期记忆；每轮注入开关
    MEMORY_INJECTION_ENABLED: bool = True
    MEMORY_INJECTION_TOP_K: int = 8
    # 追问机制（D63/D92）：后端定期扫 prism pending 追问队 → 建任务 → AI 判断发出
    FOLLOWUP_ENABLED: bool = True
    FOLLOWUP_SCAN_MINUTES: int = 30  # 扫追问队间隔
    FOLLOWUP_MAX_ASKS: int = 2  # 同一信号最多追问几次
    FOLLOWUP_EXPIRE_DAYS: int = 7  # 超过多少天未答标记 expired

    # ===== 记忆内核（prism，前端可配置）=====
    # prism 包所在目录；MCP stdio 子进程靠它拿到 PYTHONPATH
    PRISM_HOME: str = ""
    PRISM_DATA_DIR: str = ""  # 记忆 md 落盘根；空则用 prism/data
    PRISM_LLM_BASE_URL: str = ""  # OpenAI 兼容 /v1
    PRISM_LLM_API_KEY: str = ""
    PRISM_LLM_MODEL: str = ""
    PRISM_LLM_TIMEOUT: int = 120

    # 备份归档（V2 阶段6，D30/D45/D46：手动触发 + 服务器本地 + 最近 N 份滚动）
    BACKUP_DIR: str = "./data/backups"  # 快照文件存放目录（跟随部署迁移 D77）
    BACKUP_KEEP: int = 10  # 保留最近 N 份，超出删最旧

    # 访问密码（仅自己可访问：进站输入 PIN，HttpOnly cookie 记住 30 天；空=不启用）
    ACCESS_PIN: str = ""

    @property
    def cors_origins(self) -> list[str]:
        return [x.strip() for x in self.CORS_ORIGINS.split(",") if x.strip()]

    @property
    def db_path(self) -> Path:
        """sqlite 文件的绝对目录，供建目录用。"""
        raw = self.DB_URL.split("sqlite:///", 1)[-1]
        return Path(raw).resolve()

    @property
    def backup_dir(self) -> Path:
        """备份快照目录的绝对路径。"""
        return Path(self.BACKUP_DIR).resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
