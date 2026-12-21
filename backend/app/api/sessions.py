"""会话与对话（阶段6，D24v4/D25/D26/D114/D164/D166）。

关键约束：
- 会话 = dsh session_id；换人设=换会话，上下文隔离
- V1 不接记忆（D114）：不调 memory__query、不依赖 prism
- 4 段提示词按 order 拼 system（segment_type 识别身份）
- 点名文件：file_ids 显式优先 + 文件名自然语言兜底；现转、进当轮、用完不留
- D166 兜底：文件文本只放进"当轮 system"，不写入 Message、不入持久历史
"""
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request, not_found
from app.db import get_db
from app.models import (
    AgentConfig as AgentConfigModel, AgentTool,
    File as FileModel, Message, PromptSegment, Role, Session as SessionModel,
)
from app.providers.base import AsrProvider, TtsProvider
from app.schemas.common import Paginated
from app.services.agent_service import agent_service
from app.services.prompt_composer import compose_system
from app.services.text_extract import extract_text

router = APIRouter(tags=["会话"])
UID = settings.DEFAULT_USER_ID


# ---------- schemas ----------
class SessionIn(BaseModel):
    role_id: str | None = None
    name: str | None = None


class SessionOut(BaseModel):
    id: str
    name: str | None = None
    role_id: str | None = None
    device_id: str | None = None
    role_prompt: str | None = None
    created_at: str
    updated_at: str
    model_config = {"from_attributes": True}


class MessageOut(BaseModel):
    id: str
    session_id: str
    role: str
    content: str
    created_at: str
    role_id: str | None = None
    terminal: str
    kind: str
    model_config = {"from_attributes": True}


class ChatIn(BaseModel):
    content: str
    image_urls: list[str] = []
    file_ids: list[str] = []


class ChatOut(BaseModel):
    message: MessageOut
    sticker_url: str | None = None


class VoiceOut(BaseModel):
    text: str
    audio_url: str


def _get_session(db: Session, sid: str) -> SessionModel:
    s = db.get(SessionModel, sid)
    if not s or s.user_id != UID:
        raise not_found("会话", sid)
    return s


# ---------- session CRUD ----------
@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db)):
    return list(db.scalars(
        select(SessionModel).where(SessionModel.user_id == UID).order_by(SessionModel.updated_at.desc())
    ).all())


@router.post("/sessions", response_model=SessionOut, status_code=201)
def create_session(body: SessionIn, db: Session = Depends(get_db)):
    if body.role_id:
        role = db.get(Role, body.role_id)
        if not role or role.user_id != UID:
            raise not_found("人设", body.role_id)
    s = SessionModel(user_id=UID, role_id=body.role_id, name=(body.name or "").strip() or None)
    db.add(s)
    db.commit()
    db.refresh(s)
    return SessionOut.model_validate(s)


class SessionPatch(BaseModel):
    name: str | None = None


@router.patch("/sessions/{sid}", response_model=SessionOut)
def patch_session(sid: str, body: SessionPatch, db: Session = Depends(get_db)):
    """改名；名字只做展示，id(=dsh session_id) 不变，避免上下文错乱。"""
    s = _get_session(db, sid)
    if body.name is not None:
        name = body.name.strip()
        s.name = name or "新会话"
    db.commit()
    db.refresh(s)
    return SessionOut.model_validate(s)


@router.get("/sessions/{sid}/messages", response_model=Paginated[MessageOut])
def list_messages(sid: str, limit: int = 20, offset: int = 0, db: Session = Depends(get_db)):
    _get_session(db, sid)
    q = select(Message).where(Message.session_id == sid)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(Message.created_at.asc()).limit(limit).offset(offset)).all()
    return Paginated(items=[MessageOut.model_validate(m) for m in rows], total=total, limit=limit, offset=offset)


# ---------- 点名文件：现转文本（用完不留，不落 Message） ----------
def _resolve_named_files(db: Session, body: ChatIn) -> list[FileModel]:
    files: list[FileModel] = []
    if body.file_ids:
        # 显式优先
        for fid in body.file_ids:
            f = db.get(FileModel, fid)
            if not f or f.user_id != UID:
                raise bad_request("文件不存在", {"file_id": fid})
            files.append(f)
    else:
        # 自然语言兜底：文本里出现文件名就匹配（D164）
        all_files = list(db.scalars(select(FileModel).where(FileModel.user_id == UID)).all())
        for f in all_files:
            if f.name and f.name in body.content:
                files.append(f)
        # 重名/多命中属执行细节：全部带上，按名字去重
        seen = set()
        files = [f for f in files if not (f.name in seen or seen.add(f.name))]
    return files


def _file_context(files: list[FileModel]) -> str:
    if not files:
        return ""
    blocks = []
    for f in files:
        p = Path(f.storage_path)
        if not p.exists():
            continue
        text = extract_text(str(p), f.mime_type)
        blocks.append(f"[点名文件:{f.name}]\n{text}\n[/点名文件]")
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n\n（以上为本次点名的文件内容，仅本轮有效，回答后即弃用。）"


# ---------- chat：文本主入口 ----------
@router.post("/sessions/{sid}/chat", response_model=ChatOut)
def chat(sid: str, body: ChatIn, db: Session = Depends(get_db)):
    _get_session(db, sid)

    # 1) 4 段提示词 + 会话角色提示词覆盖 + 按会话工具描述填入
    sess = _get_session(db, sid)
    segments = list(db.scalars(select(PromptSegment).where(PromptSegment.user_id == UID)).all())
    from sqlalchemy import or_ as _or
    tools = list(db.scalars(
        select(AgentTool).where(AgentTool.user_id == UID).where(
            _or(AgentTool.session_id.is_(None), AgentTool.session_id == sid)
        ).order_by(AgentTool.order, AgentTool.id)
    ).all())
    from app.services.injection_service import get_injection_text
    memory_text = get_injection_text(db)  # V2 阶段3：每轮固定注入投喂后攒的记忆快照（D90）
    system = compose_system(
        segments, role_prompt=sess.role_prompt, tools=tools, memory_text=memory_text,
    )["text"]

    # 2) 点名文件当轮上下文（D164/D166：不写入持久消息）
    files = _resolve_named_files(db, body)
    file_ctx = _file_context(files)
    if file_ctx:
        system = system + "\n\n" + file_ctx if system else file_ctx

    # 3) 取历史消息（原文级；V1 只有 dsh 持久 + SQLite 双存，上下文源为 dsh session）
    history = list(db.scalars(
        select(Message).where(Message.session_id == sid).order_by(Message.created_at.asc())
    ).all())
    messages = [{"role": m.role, "content": m.content} for m in history]

    cfg = db.scalar(select(AgentConfigModel).where(AgentConfigModel.user_id == UID))

    # 4) 调 agent（唯一入口）
    reply_text = agent_service.reply(
        session_id=sid, messages=messages, system_prompt=system,
        max_output_tokens=cfg.max_output_tokens if cfg else None,
    )

    # 5) 落两条消息（用户文本 + 回复）；文件内容不落库
    user_msg = Message(session_id=sid, user_id=UID, role="user", content=body.content,
                       terminal="pc", kind="body", role_id=sess.role_id)
    bot_msg = Message(session_id=sid, user_id=UID, role="assistant", content=reply_text,
                      terminal="pc", kind="body", role_id=sess.role_id)
    db.add_all([user_msg, bot_msg])
    sess.updated_at = datetime.now().isoformat()
    db.commit()
    db.refresh(bot_msg)
    return ChatOut(message=MessageOut.model_validate(bot_msg), sticker_url=None)


# ---------- voice：ASR -> 真实 Agent -> TTS（未配置端点则明确报错） ----------
def _asr() -> AsrProvider:
    from app.providers.http_stub import OpenAiCompatibleAsr
    return OpenAiCompatibleAsr()


def _tts() -> TtsProvider:
    from app.providers.http_stub import OpenAiCompatibleTts
    return OpenAiCompatibleTts()


@router.post("/sessions/{sid}/voice", response_model=VoiceOut)
async def voice(sid: str, audio: UploadFile = File(...), db: Session = Depends(get_db)):
    _get_session(db, sid)
    raw = await audio.read()
    text = _asr().transcribe(raw, audio.filename or "audio.wav")
    # 复用 chat 的文本链路（不含文件点名）
    result = chat(sid, ChatIn(content=text), db)
    wav = _tts().synthesize(result.message.content)
    from app.api.files import _upload_dir
    from app.models import new_id
    name = f"tts_{new_id()}.wav"
    (_upload_dir() / name).write_bytes(wav)
    return VoiceOut(text=text, audio_url=f"{settings.API_PREFIX}/voice-audio/{name}")


@router.get("/voice-audio/{name}")
def voice_audio(name: str):
    """TTS 生成的音频。只取白名单文件名，防目录穿越。"""
    if not name.startswith("tts_") or not name.endswith(".wav"):
        raise not_found("音频", name)
    from app.api.files import _upload_dir
    p = _upload_dir() / Path(name).name
    if not p.exists():
        raise not_found("音频", name)
    return FileResponse(str(p), media_type="audio/wav")

