"""SQLAlchemy 引擎、会话与建表。V1 表一次建全（D115），不做 Alembic（D108 不过度）。"""
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _ensure_sqlite_dir() -> None:
    db_file = settings.db_path
    db_file.parent.mkdir(parents=True, exist_ok=True)


_ensure_sqlite_dir()

engine = create_engine(
    settings.DB_URL,
    connect_args={"check_same_thread": False} if settings.DB_URL.startswith("sqlite") else {},
    echo=False,
)

if settings.DB_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.close()

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # 导入模型以确保全部注册到 Base.metadata
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_legacy_columns()
    seed_defaults()


def _migrate_legacy_columns() -> None:
    """轻量幂等迁移（D108 不过度用 Alembic）：给旧库补新增列。

    create_all 只建新表、不改已存在的表结构，故 sessions.role_prompt 需手动补。
    """
    if not settings.DB_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        def add_col(table: str, col: str, ddl: str) -> None:
            cols = {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
            if cols and col not in cols:
                conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {col} {ddl}")

        add_col("sessions", "role_prompt", "TEXT")
        add_col("sessions", "name", "TEXT DEFAULT '新会话'")
        add_col("agent_configs", "assistant_name", "TEXT DEFAULT 'Scrollwork'")
        add_col("agent_configs", "assistant_subtitle", "TEXT DEFAULT '你的私人助理'")
        add_col("agent_configs", "assistant_avatar", "TEXT")
        add_col("favorites", "images", "TEXT")
        add_col("ledger_entries", "kind", "TEXT")
        add_col("ledger_entries", "category", "TEXT")


def seed_defaults() -> None:
    """首次启动种入默认行：User / 4 段提示词 / AgentConfig / 通用工具。幂等。"""
    from sqlalchemy import select

    from app.models import AgentConfig, AgentTool, PromptSegment, User

    with SessionLocal() as db:
        uid = settings.DEFAULT_USER_ID
        if db.get(User, uid) is None:
            db.add(User(id=uid))
            db.flush()

        if db.scalar(select(PromptSegment).where(PromptSegment.user_id == uid).limit(1)) is None:
            defaults = [
                ("system", 0, True, "你是一个 helpful、简洁、诚实的中文助手。"),
                ("role", 1, True, "你的名字是小声。说话自然、口语化，不啰嗦。"),
                ("memory", 2, True, ""),
                ("tool", 3, True, "（本版工具规则：控制类操作前先向用户确认。）"),
            ]
            for seg_type, order, enabled, content in defaults:
                db.add(PromptSegment(
                    user_id=uid, segment_type=seg_type, order=order,
                    enabled=enabled, content=content,
                ))
            db.flush()
        else:
            # V2 一次性升级：把 V1 的记忆段占位文案换成 V2 说明（仅当内容仍是旧占位，绝不覆盖用户编辑）
            old_memory = db.scalar(
                select(PromptSegment).where(PromptSegment.user_id == uid,
                                            PromptSegment.segment_type == "memory")
            )
            if old_memory and (old_memory.content or "").strip() == "（本版不接记忆，此段保留占位）":
                old_memory.content = ""

        if db.scalar(select(AgentConfig).where(AgentConfig.user_id == uid).limit(1)) is None:
            db.add(AgentConfig(user_id=uid, max_output_tokens=None))

        # 通用工具（session_id 为空）：首次种入，之后用户可在前端开关/改描述/加专属
        if db.scalar(select(AgentTool).where(AgentTool.user_id == uid).limit(1)) is None:
            defaults_tools = [
                ("memory__query", "查询记忆", "从长期记忆中检索与当前问题相关的历史信息。", 0),
                ("memory__ingest", "写入记忆", "把值得长期保留的信息写入记忆库。", 1),
                ("records__create", "写日记", "创建一条日记/随手记。", 2),
                ("ledger__query", "查询账本", "按时间或维度统计收入、支出与余额。", 3),
                ("device__invoke", "控制设备", "向已注册设备下发动作；执行前需向用户确认。", 4),
            ]
            for key, name, desc, order in defaults_tools:
                db.add(AgentTool(user_id=uid, tool_key=key, name=name,
                                 description=desc, enabled=True, session_id=None, order=order))
        db.commit()
