"""记忆对接接口（V2 阶段1）：状态自述 + MCP 工具直连验证 + 八格投喂构造器。

阶段9：前端可配置 prism 的 LLM 端点与真实数据投喂；密钥只在服务端进程内/环境变量里流转。

记忆对接：状态自述 + 真投喂 + 条目/挖掘/注入/追问出口，契约见 prism，
此处提供手动投喂入口供端到端验证，不做业务表落库（记忆数据归 prism）。
"""
import json
from pathlib import Path

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import bad_request
from app.db import get_db
from app.providers.memory import make_item
from app.services.ingest_service import cursor_status, run_ingest
from app.services.memory_service import memory_service

router = APIRouter(prefix="/memory", tags=["记忆"])

UID = settings.DEFAULT_USER_ID


class StatusOut(BaseModel):
    configured_provider: str
    runtime: dict


@router.get("/status", response_model=StatusOut)
def memory_status():
    """当前 provider 与连接位。前端/冒烟据此确认真实内核连接是否生效。"""
    return {"configured_provider": settings.MEMORY_PROVIDER, "runtime": memory_service.status()}


# ---------- 阶段9：前端配置 prism 的 LLM 端点 ----------
def _env_file() -> Path:
    return Path(__file__).resolve().parents[2] / ".env"


def _upsert_env(updates: dict[str, object]) -> None:
    """把前端保存的旋钮写回 backend/.env；密钥也只存在本机该文件，接口读回永远打码。"""
    if not updates:
        return
    path = _env_file()
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    out: list[str] = []
    seen: set[str] = set()
    for line in lines:
        hit = next((k for k in updates
                    if line.strip().startswith(k + "=") or line.strip().startswith("export " + k + "=")), None)
        if hit:
            if hit not in seen:
                out.append(f"{hit}={json.dumps(str(updates[hit]), ensure_ascii=False)}")
                seen.add(hit)
            continue
        out.append(line)
    for k, v in updates.items():
        if k not in seen:
            out.append(f"{k}={json.dumps(str(v), ensure_ascii=False)}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def _llm_config_out() -> dict:
    return {
        "provider": settings.MEMORY_PROVIDER,
        "base_url": settings.PRISM_LLM_BASE_URL,
        "model": settings.PRISM_LLM_MODEL,
        "timeout": settings.PRISM_LLM_TIMEOUT,
        "api_key_set": bool(settings.PRISM_LLM_API_KEY),
        "configured": bool(settings.PRISM_LLM_BASE_URL and settings.PRISM_LLM_MODEL),
        "prism_home": settings.PRISM_HOME,
        "data_dir": settings.PRISM_DATA_DIR,
        "runtime": memory_service.status(),
    }


class LlmConfigIn(BaseModel):
    # None = 不改；空串 = 清空
    base_url: str | None = None
    api_key: str | None = None
    model: str | None = None
    timeout: int | None = Field(default=None, ge=1, le=600)
    provider: str | None = None
    prism_home: str | None = None
    data_dir: str | None = None


@router.get("/llm-config")
def memory_llm_config():
    """读回 prism LLM 配置；密钥只回是否设置，绝不回明文。"""
    return _llm_config_out()


@router.patch("/llm-config")
def memory_llm_config_patch(body: LlmConfigIn):
    """前端填完 API 后保存：进程内即时生效 + 写回 .env + 重置 provider 缓存。"""
    updates: dict[str, object] = {}
    if body.base_url is not None:
        settings.PRISM_LLM_BASE_URL = body.base_url.strip()
        updates["PRISM_LLM_BASE_URL"] = settings.PRISM_LLM_BASE_URL
    if body.api_key is not None:
        settings.PRISM_LLM_API_KEY = body.api_key.strip()
        updates["PRISM_LLM_API_KEY"] = settings.PRISM_LLM_API_KEY
    if body.model is not None:
        settings.PRISM_LLM_MODEL = body.model.strip()
        updates["PRISM_LLM_MODEL"] = settings.PRISM_LLM_MODEL
    if body.timeout is not None:
        settings.PRISM_LLM_TIMEOUT = body.timeout
        updates["PRISM_LLM_TIMEOUT"] = body.timeout
    if body.provider is not None:
        if body.provider != "mcp":
            raise bad_request("provider 只能是 mcp", {"provider": body.provider})
        settings.MEMORY_PROVIDER = body.provider
        updates["MEMORY_PROVIDER"] = body.provider
    if body.prism_home is not None:
        settings.PRISM_HOME = body.prism_home.strip()
        updates["PRISM_HOME"] = settings.PRISM_HOME
    if body.data_dir is not None:
        settings.PRISM_DATA_DIR = body.data_dir.strip()
        updates["PRISM_DATA_DIR"] = settings.PRISM_DATA_DIR
    _upsert_env(updates)
    memory_service.reset()
    return _llm_config_out()


# ---------- 记忆系统提示词：前端可配置（dig / judge / followup） ----------
@router.get("/prompts")
def memory_prompts_list():
    """三段提示词 + 内置默认 + 来源标记；落盘在数据目录 prompts/。"""
    from app.services.prism_prompt_service import list_prompts
    return list_prompts()


class PromptIn(BaseModel):
    content: str


@router.put("/prompts/{key}")
def memory_prompt_save(key: str, body: PromptIn):
    """保存某段提示词：写数据目录 prompts/<key>.md，MCP/追问即时生效。"""
    from app.services.prism_prompt_service import PROMPTS, save_prompt
    if key not in PROMPTS:
        raise bad_request("未知提示词", {"key": key, "allowed": list(PROMPTS)})
    return save_prompt(key, body.content)


@router.post("/prompts/{key}/reset")
def memory_prompt_reset(key: str):
    """恢复内置默认：删除自定义落盘文件。"""
    from app.services.prism_prompt_service import PROMPTS, reset_prompt
    if key not in PROMPTS:
        raise bad_request("未知提示词", {"key": key, "allowed": list(PROMPTS)})
    return reset_prompt(key)


class ItemIn(BaseModel):
    text: str
    kind: str
    speaker: str = ""
    role_id: str | None = None
    day: str | None = None
    locator: str | None = None
    revision: int = 1
    updated_at: str | None = None


class IngestIn(BaseModel):
    user_id: str = UID
    items: list[ItemIn]
    compress_llm: bool = True


@router.post("/ingest")
def memory_ingest(body: IngestIn):
    """手动投喂：入参经八格构造器规整后调用 memory__ingest。"""
    items = [make_item(**it.model_dump()) for it in body.items]
    return memory_service.ingest(user_id=body.user_id, items=items, compress_llm=body.compress_llm)


class QueryIn(BaseModel):
    query: str
    user_id: str = UID
    top_k: int = Field(default=5, ge=1, le=50)
    role_id: str | None = None
    include_provenance: bool = False
    item_ids: list[str] | None = None
    day_from: str | None = None
    day_to: str | None = None


@router.post("/query")
def memory_query(body: QueryIn):
    """直连 memory__query：验证 role_id / 出处开关 / 时间段透传。"""
    return memory_service.query(
        user_id=body.user_id, query=body.query, top_k=body.top_k, role_id=body.role_id,
        include_provenance=body.include_provenance, item_ids=body.item_ids,
        day_from=body.day_from, day_to=body.day_to,
    )


@router.get("/pending")
def memory_pending(queue: str = "question"):
    """扫 pending 队列（阶段5追问用），阶段1返回空。"""
    return memory_service.pending(owner=UID, queue=queue)


# ---------- 可视化：条目盘点 + 手动挖掘 + 条目动作 ----------
class EntriesIn(BaseModel):
    user_id: str = UID
    limit: int = Field(default=200, ge=1, le=500)
    day_from: str | None = None
    day_to: str | None = None
    kind: str | None = None  # diary / dialogue_agent / fact 等


@router.post("/entries")
def memory_entries(body: EntriesIn | None = None):
    """全量条目盘点（无 text 的 query 条件盘点）：供前端可视列表。"""
    b = body or EntriesIn()
    return memory_service.entries(user_id=b.user_id, limit=b.limit,
                                  day_from=b.day_from, day_to=b.day_to, kind=b.kind)


class DigIn(BaseModel):
    user_id: str = UID
    day: str | None = None  # 软提示：只挖该月原料，空=全部


@router.post("/dig")
def memory_dig(body: DigIn | None = None):
    """手动触发挖掘：对本批原料再跑一次 provider 提炼（幂等）。"""
    b = body or DigIn()
    return memory_service.dig(user_id=b.user_id, day=b.day)


class ActEntryIn(BaseModel):
    action: str  # 忘掉 / 恢复 / 归档 / 记忆 / 标志 等
    key: str     # 条目 hash
    user_id: str = UID
    payload: dict = Field(default_factory=dict)


@router.post("/act")
def memory_act(body: ActEntryIn):
    """条目软标记动作（不做物理删除，符合 prism 契约）。"""
    return memory_service.act_entry(user_id=body.user_id, action=body.action,
                                    key=body.key, payload=body.payload)


# ---------- 阶段2：投喂（手动 + 游标状态） ----------
class IngestRunIn(BaseModel):
    full: bool = False  # True=忽略游标全量重投；默认只投增量


@router.post("/ingest/run")
def memory_ingest_run(body: IngestRunIn | None = None, db: Session = Depends(get_db)):
    """手动触发投喂：收集对话+日记增量 → 压缩 → memory__ingest → 推进游标。"""
    return run_ingest(db, full=bool(body and body.full))


@router.get("/ingest/status")
def memory_ingest_status(db: Session = Depends(get_db)):
    """投喂游标状态：各来源投到哪、定时开关与压缩阈值（前端可展示）。"""
    return cursor_status(db)


# ---------- 阶段3：被动注入缓存 ----------
@router.get("/injection")
def memory_injection(db: Session = Depends(get_db)):
    """查看当前注入文本快照（每轮对话注入到 memory 段的内容）。"""
    from app.services.injection_service import injection_status
    return injection_status(db)


class InjectionRebuildIn(BaseModel):
    query: str = ""  # 攒注入用的检索词；默认空=取近期全量快照（按时间倒序）


@router.post("/injection/rebuild")
def memory_injection_rebuild(body: InjectionRebuildIn | None = None, db: Session = Depends(get_db)):
    """手动重攒注入文本：查一次 memory__query 覆盖缓存。"""
    from app.services.injection_service import rebuild_injection
    return rebuild_injection(db, query=(body.query if body else "") or "")


# ---------- 阶段5：追问机制（D63/D92） ----------
@router.get("/followup")
def followup_list(db: Session = Depends(get_db)):
    """追问任务状态：各状态计数 + 明细（前端展示）。"""
    from app.services.followup_service import followup_status
    return followup_status(db)


class FollowupScanIn(BaseModel):
    force: bool = False  # True=忽略 AI 时机判断，强制发出（手动测试用）


@router.post("/followup/scan")
def followup_scan(body: FollowupScanIn | None = None, db: Session = Depends(get_db)):
    """手动跑一次追问链路：扫队列 → 建任务 → 判断发出 → 清过期。"""
    from app.services.followup_service import run_scan_once
    result = run_scan_once(db)
    # force 时对刚建的 pending 任务强制发一轮（便于验收，不受 AI 判断影响）
    if body and body.force:
        from app.services.followup_service import emit_due
        result["force_emit"] = emit_due(db, force=True)
    return result


class FollowupAnswerIn(BaseModel):
    task_id: str


@router.post("/followup/answer")
def followup_answer(body: FollowupAnswerIn, db: Session = Depends(get_db)):
    """标记追问已答：asked → answered。"""
    from app.services.followup_service import mark_answered
    return mark_answered(db, body.task_id)
