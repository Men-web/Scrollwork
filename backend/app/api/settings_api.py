"""配置接口：4段提示词 + 工具条目 + 会话角色提示词 + agent-config + provider 切换。全部前端可调。"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, conflict, not_found
from app.db import get_db
from app.models import (
    AgentConfig as AgentConfigModel, AgentTool, PromptSegment,
    Session as SessionModel,
)
from app.services.agent_service import agent_service
from app.services.prompt_composer import compose_system

router = APIRouter(tags=["配置"])
UID = settings.DEFAULT_USER_ID
SEGMENT_TYPES = {"system", "role", "memory", "tool"}


class SegmentOut(BaseModel):
    id: str
    segment_type: str
    order: int
    enabled: bool
    content: str
    model_config = {"from_attributes": True}


class SegmentIn(BaseModel):
    segment_type: str
    order: int = 0
    enabled: bool = True
    content: str = ""


class SegmentPatch(BaseModel):
    order: int | None = None
    enabled: bool | None = None
    content: str | None = None  # segment_type 建后不改（24号契约）


class AgentConfigOut(BaseModel):
    id: str
    max_output_tokens: int | None = None
    agent_provider: str
    asr_provider: str
    tts_provider: str
    assistant_name: str = "Scrollwork"
    assistant_subtitle: str = "你的私人助理"
    assistant_avatar: str | None = None
    model_config = {"from_attributes": True}


class AgentConfigPatch(BaseModel):
    max_output_tokens: int | None = Field(default=None, ge=1)
    agent_provider: str | None = None
    asr_provider: str | None = None
    tts_provider: str | None = None
    assistant_name: str | None = None
    assistant_subtitle: str | None = None
    assistant_avatar: str | None = None


# ---------- 工具条目 ----------
class ToolOut(BaseModel):
    id: str
    tool_key: str
    name: str
    description: str
    enabled: bool
    session_id: str | None = None
    order: int
    model_config = {"from_attributes": True}


class ToolIn(BaseModel):
    tool_key: str
    name: str
    description: str = ""
    enabled: bool = True
    session_id: str | None = None
    order: int = 0


class ToolPatch(BaseModel):
    name: str | None = None
    description: str | None = None
    enabled: bool | None = None
    order: int | None = None


class RolePromptIn(BaseModel):
    role_prompt: str | None = None


class PreviewOut(BaseModel):
    text: str
    breakdown: list[dict]
    enabled_tools: list[dict] = []


@router.get("/prompt-segments", response_model=list[SegmentOut])
def list_segments(db: Session = Depends(get_db)):
    return list(db.scalars(
        select(PromptSegment).where(PromptSegment.user_id == UID).order_by(PromptSegment.order)
    ).all())


@router.post("/prompt-segments", response_model=SegmentOut, status_code=201)
def create_segment(body: SegmentIn, db: Session = Depends(get_db)):
    if body.segment_type not in SEGMENT_TYPES:
        raise bad_request("segment_type 非法", {"segment_type": body.segment_type})
    if db.scalar(select(PromptSegment).where(PromptSegment.user_id == UID, PromptSegment.segment_type == body.segment_type)):
        raise conflict("该段已存在", {"segment_type": body.segment_type})
    s = PromptSegment(user_id=UID, segment_type=body.segment_type, order=body.order,
                      enabled=body.enabled, content=body.content)
    db.add(s)
    db.commit()
    db.refresh(s)
    return SegmentOut.model_validate(s)


@router.patch("/prompt-segments/{sid}", response_model=SegmentOut)
def patch_segment(sid: str, body: SegmentPatch, db: Session = Depends(get_db)):
    s = db.get(PromptSegment, sid)
    if not s or s.user_id != UID:
        raise not_found("提示词段", sid)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(s, k, v)
    db.commit()
    db.refresh(s)
    return SegmentOut.model_validate(s)


@router.get("/agent-config", response_model=AgentConfigOut)
def get_agent_config(db: Session = Depends(get_db)):
    cfg = db.scalar(select(AgentConfigModel).where(AgentConfigModel.user_id == UID))
    if not cfg:
        raise not_found("AgentConfig", UID)
    return AgentConfigOut(
        id=cfg.id, max_output_tokens=cfg.max_output_tokens,
        agent_provider=settings.AGENT_PROVIDER,
        asr_provider=settings.ASR_PROVIDER,
        tts_provider=settings.TTS_PROVIDER,
        assistant_name=cfg.assistant_name or "Scrollwork",
        assistant_subtitle=cfg.assistant_subtitle or "你的私人助理",
        assistant_avatar=cfg.assistant_avatar,
    )


@router.patch("/agent-config", response_model=AgentConfigOut)
def patch_agent_config(body: AgentConfigPatch, db: Session = Depends(get_db)):
    cfg = db.scalar(select(AgentConfigModel).where(AgentConfigModel.user_id == UID))
    if not cfg:
        raise not_found("AgentConfig", UID)
    if body.max_output_tokens is not None:
        cfg.max_output_tokens = body.max_output_tokens
    # 助理身份（侧栏可编辑）
    if body.assistant_name is not None:
        cfg.assistant_name = body.assistant_name.strip() or "Scrollwork"
    if body.assistant_subtitle is not None:
        cfg.assistant_subtitle = body.assistant_subtitle.strip() or "你的私人助理"
    if body.assistant_avatar is not None:
        cfg.assistant_avatar = body.assistant_avatar or None
    # provider 切换：改运行时 settings（进程内生效；持久切换在 .env）
    if body.agent_provider is not None:
        if body.agent_provider not in {"openai_compatible", "dsh"}:
            raise bad_request("agent_provider 只能是 openai_compatible|dsh")
        settings.AGENT_PROVIDER = body.agent_provider
        agent_service.reset()
    if body.asr_provider is not None:
        if body.asr_provider != "openai_compatible":
            raise bad_request("asr_provider 只能是 openai_compatible")
        settings.ASR_PROVIDER = body.asr_provider
    if body.tts_provider is not None:
        if body.tts_provider != "openai_compatible":
            raise bad_request("tts_provider 只能是 openai_compatible")
        settings.TTS_PROVIDER = body.tts_provider
    db.commit()
    return AgentConfigOut(
        id=cfg.id, max_output_tokens=cfg.max_output_tokens,
        agent_provider=settings.AGENT_PROVIDER,
        asr_provider=settings.ASR_PROVIDER,
        tts_provider=settings.TTS_PROVIDER,
        assistant_name=cfg.assistant_name or "Scrollwork",
        assistant_subtitle=cfg.assistant_subtitle or "你的私人助理",
        assistant_avatar=cfg.assistant_avatar,
    )


# ---------- 工具条目：逐项开关 + 可编辑描述 + 归属会话（分角色） ----------
@router.get("/agent-tools", response_model=list[ToolOut])
def list_tools(session_id: str | None = None, db: Session = Depends(get_db)):
    """session_id 传入时返回「通用 + 该会话专属」；不传只返回通用工具。"""
    q = select(AgentTool).where(AgentTool.user_id == UID)
    if session_id:
        q = q.where(or_(AgentTool.session_id.is_(None), AgentTool.session_id == session_id))
    else:
        q = q.where(AgentTool.session_id.is_(None))
    return list(db.scalars(q.order_by(AgentTool.order, AgentTool.id)).all())


@router.post("/agent-tools", response_model=ToolOut, status_code=201)
def create_tool(body: ToolIn, db: Session = Depends(get_db)):
    if not body.tool_key.strip():
        raise bad_request("tool_key 不能为空")
    dup = db.scalar(select(AgentTool).where(
        AgentTool.user_id == UID, AgentTool.tool_key == body.tool_key,
        AgentTool.session_id == body.session_id,
    ))
    if dup:
        raise conflict("同一归属下工具标识已存在", {"tool_key": body.tool_key})
    t = AgentTool(
        user_id=UID, tool_key=body.tool_key.strip(), name=body.name.strip() or body.tool_key,
        description=body.description, enabled=body.enabled,
        session_id=body.session_id, order=body.order,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return ToolOut.model_validate(t)


@router.patch("/agent-tools/{tid}", response_model=ToolOut)
def patch_tool(tid: str, body: ToolPatch, db: Session = Depends(get_db)):
    t = db.get(AgentTool, tid)
    if not t or t.user_id != UID:
        raise not_found("工具", tid)
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(t, k, v)
    db.commit()
    db.refresh(t)
    return ToolOut.model_validate(t)


@router.delete("/agent-tools/{tid}", status_code=204)
def delete_tool(tid: str, db: Session = Depends(get_db)):
    t = db.get(AgentTool, tid)
    if not t or t.user_id != UID:
        raise not_found("工具", tid)
    db.delete(t)
    db.commit()
    return None


# ---------- 会话角色提示词 + system 预览 ----------
@router.patch("/sessions/{sid}/role-prompt")
def patch_role_prompt(sid: str, body: RolePromptIn, db: Session = Depends(get_db)):
    s = db.get(SessionModel, sid)
    if not s or s.user_id != UID:
        raise not_found("会话", sid)
    s.role_prompt = body.role_prompt
    db.commit()
    return {"id": s.id, "role_prompt": s.role_prompt}


@router.get("/prompt-preview", response_model=PreviewOut)
def prompt_preview(session_id: str | None = None, db: Session = Depends(get_db)):
    """前端可视化：按当前会话组装出的最终 system prompt + 每段注入明细。"""
    segments = list(db.scalars(select(PromptSegment).where(PromptSegment.user_id == UID)).all())
    sess = db.get(SessionModel, session_id) if session_id else None
    role_prompt = sess.role_prompt if sess and sess.user_id == UID else None
    q = select(AgentTool).where(AgentTool.user_id == UID)
    if session_id:
        q = q.where(or_(AgentTool.session_id.is_(None), AgentTool.session_id == session_id))
    else:
        q = q.where(AgentTool.session_id.is_(None))
    tools = list(db.scalars(q.order_by(AgentTool.order, AgentTool.id)).all())
    from app.services.injection_service import get_injection_text
    return compose_system(segments, role_prompt=role_prompt, tools=tools,
                          memory_text=get_injection_text(db))
