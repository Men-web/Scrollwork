"""V1 逻辑模型的 SQLAlchemy 实现。字段对齐 09-数据模型.md（截至 D170）。

V1 建表范围（18-V1任务书 阶段1）：
  User / Record / Favorite / FavoriteTag / FavoriteTagLink /
  Session / Role / Message / PromptSegment / AgentConfig /
  File / LedgerEntry / LedgerDimension / LedgerDimensionValue / LedgerEntryTagValue /
  AgentTool（工具条目：逐项开关 + 可编辑描述 + 归属会话即分角色）
不建（属 V3/V4）：Inventory / Device / Capability / 世界状态相关表
Todo：代办最小闭环（标题/说明/截止日/优先级/分类/完成态）
"""
import uuid
from datetime import datetime, timezone  # noqa: F401  timezone 供 utcnow 使用

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def new_id() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())


class Record(Base):
    __tablename__ = "records"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    content: Mapped[str] = mapped_column(Text)
    day: Mapped[str] = mapped_column(String, index=True)  # YYYY-MM-DD（D94/D126）
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())
    updated_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat(), onupdate=lambda: utcnow().isoformat())


class File(Base):
    __tablename__ = "files"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    storage_path: Mapped[str] = mapped_column(String)
    url: Mapped[str] = mapped_column(String)
    size: Mapped[int] = mapped_column(Integer)
    mime_type: Mapped[str] = mapped_column(String)
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())
    # 无 text_content 列：读取时现转、用完不留（D124）


class Favorite(Base):
    __tablename__ = "favorites"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String, index=True)  # image|link|text|file_view
    content: Mapped[str] = mapped_column(Text)  # text/link 的主内容；image 为兼容旧版仍存首图 URL
    images: Mapped[str | None] = mapped_column(Text, nullable=True)  # image 多图 JSON 数组，null=用 content
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())


class FavoriteTag(Base):
    __tablename__ = "favorite_tags"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_favtag_user_name"),)


class FavoriteTagLink(Base):
    __tablename__ = "favorite_tag_links"
    favorite_id: Mapped[str] = mapped_column(String, ForeignKey("favorites.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[str] = mapped_column(String, ForeignKey("favorite_tags.id", ondelete="CASCADE"), primary_key=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    prompt_config: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON 文本
    device_id: Mapped[str | None] = mapped_column(String, nullable=True)  # V1 普通字段，V4 补外键


class Session(Base):
    __tablename__ = "sessions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)  # = dsh session_id
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    role_id: Mapped[str | None] = mapped_column(String, ForeignKey("roles.id"), nullable=True)
    device_id: Mapped[str | None] = mapped_column(String, nullable=True)  # 同上
    # 会话级角色提示词：非空时覆盖全局 role 段（D23 v4 人设=会话；D42 角色段随人设变）
    role_prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 会话可读名字（默认"新会话"）；id 仍是 dsh session_id，名字只做展示
    name: Mapped[str] = mapped_column(String, default="新会话")
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())
    updated_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat(), onupdate=lambda: utcnow().isoformat())


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(String, ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"))
    role: Mapped[str] = mapped_column(String)  # user | assistant
    content: Mapped[str] = mapped_column(Text)
    role_id: Mapped[str | None] = mapped_column(String, nullable=True)
    terminal: Mapped[str] = mapped_column(String, default="pc")
    kind: Mapped[str] = mapped_column(String, default="body")  # body | trigger
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat(), index=True)


class PromptSegment(Base):
    __tablename__ = "prompt_segments"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    segment_type: Mapped[str] = mapped_column(String)  # system|role|memory|tool
    order: Mapped[int] = mapped_column(Integer)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    content: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("user_id", "segment_type", name="uq_promptseg_user_type"),)


class AgentConfig(Base):
    __tablename__ = "agent_configs"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), unique=True, index=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 助理身份（侧栏可编辑）：名字 / 副标题提示语 / 头像（/api/files/image 静态 URL 或 data URL）
    assistant_name: Mapped[str] = mapped_column(String, default="Scrollwork")
    assistant_subtitle: Mapped[str] = mapped_column(String, default="你的私人助理")
    assistant_avatar: Mapped[str | None] = mapped_column(String, nullable=True)


class AgentTool(Base):
    """工具条目：逐项开关 + 可编辑描述 + 归属会话（分角色）。

    session_id 为空 = 通用工具（所有会话/人设共用）；
    session_id 非空 = 该会话专属，聊天时只有该会话会带上（D35 条目级开关 + D42 角色维度）。
    工具描述在 chat 时填入 tool 段（D37 工具段放规则/描述，定义本身由 dsh 发给模型）。
    """
    __tablename__ = "agent_tools"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    tool_key: Mapped[str] = mapped_column(String)          # 稳定标识，如 memory__query
    name: Mapped[str] = mapped_column(String)              # 展示名
    description: Mapped[str] = mapped_column(Text, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    session_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (Index("ix_agenttool_user_session", "user_id", "session_id"),)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    amount: Mapped[float] = mapped_column(Numeric(14, 2))  # 存储 decimal，JSON 定点字符串（恒为正数）
    day: Mapped[str] = mapped_column(String, index=True)
    note: Mapped[str | None] = mapped_column(String, nullable=True)
    # 收支方向显式字段（income|expense|transfer）：不再依赖"维度值恰好叫支出"的脆弱约定。
    # 空值兼容旧账目：旧逻辑按命中名为"支出"的维度值判定。
    kind: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    category: Mapped[str | None] = mapped_column(String, nullable=True)  # 分类文本，如 餐饮/工资/交通
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())


class LedgerDimension(Base):
    __tablename__ = "ledger_dimensions"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String)
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_ledgerdim_user_name"),)


class LedgerDimensionValue(Base):
    __tablename__ = "ledger_dimension_values"
    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    dimension_id: Mapped[str] = mapped_column(String, ForeignKey("ledger_dimensions.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String)
    initial_balance: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    __table_args__ = (UniqueConstraint("dimension_id", "name", name="uq_ledgerdimval_dim_name"),)


class LedgerEntryTagValue(Base):
    __tablename__ = "ledger_entry_tag_values"
    entry_id: Mapped[str] = mapped_column(String, ForeignKey("ledger_entries.id", ondelete="CASCADE"), primary_key=True)
    dimension_id: Mapped[str] = mapped_column(String, ForeignKey("ledger_dimensions.id"), primary_key=True)
    value_id: Mapped[str] = mapped_column(String, ForeignKey("ledger_dimension_values.id"), primary_key=True)
    __table_args__ = (Index("ix_ledger_tag_entry_dim", "entry_id", "dimension_id"),)


class Todo(Base):
    """代办（时间线性任务）：第一版最小 CRUD，AI 提案/定期汇总留待后续。"""
    __tablename__ = "todos"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_day: Mapped[str | None] = mapped_column(String, nullable=True, index=True)  # YYYY-MM-DD
    priority: Mapped[str] = mapped_column(String, default="medium")  # low | medium | high
    category: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    done: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_day: Mapped[str] = mapped_column(String, index=True)  # YYYY-MM-DD
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())
    updated_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat(), onupdate=lambda: utcnow().isoformat())
    completed_at: Mapped[str | None] = mapped_column(String, nullable=True)


class IngestCursor(Base):
    """V2 投喂游标：按来源记录已投喂到的时间，定时/手动只投增量，避免每天重复投喂。

    属"投喂状态"轻量日志表（任务书阶段2 允许），不是记忆数据本体——记忆真物归 prism。
    source = diary | dialogue。last_created_at 为已投喂的最大 created_at（ISO 字符串，字典序即时间序）。
    """
    __tablename__ = "memory_ingest_cursors"

    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), primary_key=True)
    source: Mapped[str] = mapped_column(String, primary_key=True)  # diary | dialogue
    last_created_at: Mapped[str | None] = mapped_column(String, nullable=True)
    last_run_at: Mapped[str | None] = mapped_column(String, nullable=True)
    last_count: Mapped[int] = mapped_column(Integer, default=0)


class MemoryInjection(Base):
    """V2 被动注入缓存（D21 v2/D90）：投喂后查一次 memory__query 攒成文本缓存，每轮对话固定注入。

    不是记忆本体（真物归 prism），只是检索快照的宿主侧缓存。每用户一条，覆盖更新。
    """
    __tablename__ = "memory_injections"

    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), primary_key=True)
    text: Mapped[str] = mapped_column(Text, default="")
    item_count: Mapped[int] = mapped_column(Integer, default=0)
    built_at: Mapped[str | None] = mapped_column(String, nullable=True)
    query_used: Mapped[str] = mapped_column(String, default="")


class FollowupTask(Base):
    """V2 阶段5 追问任务（D63/D92）：后端扫 prism pending 第五队"追问"后建的宿主侧任务。

    追问信号真物在 prism（落盘 md/索引），这里只记宿主侧任务状态：
    status = pending | asked | answered | expired；措辞与发出时机归 echo（AI 判断，D63），
    prism 只给"哪里需要问"（signal/主题），不给话术。
    """
    __tablename__ = "followup_tasks"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(String, ForeignKey("users.id"), index=True)
    signal_id: Mapped[str] = mapped_column(String, index=True)  # prism pending 追问项的 id，去重键
    topic: Mapped[str] = mapped_column(Text, default="")  # 记忆给的"哪里需要问"
    status: Mapped[str] = mapped_column(String, default="pending", index=True)
    asked_count: Mapped[int] = mapped_column(Integer, default=0)
    wording: Mapped[str | None] = mapped_column(Text, nullable=True)  # echo 生成的话术
    session_id: Mapped[str | None] = mapped_column(String, nullable=True)  # 经哪个会话/App 发出
    role_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default=lambda: utcnow().isoformat())
    asked_at: Mapped[str | None] = mapped_column(String, nullable=True)
    expired_at: Mapped[str | None] = mapped_column(String, nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "signal_id", name="uq_followup_user_signal"),)
