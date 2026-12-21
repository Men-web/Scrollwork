"""记忆系统提示词（prism 内核两段）。

两段提示词的唯一真物落在 PRISM_DATA_DIR/prompts/ 下：
- dig.md     挖掘提炼（prism LlmProvider 的 system prompt）
- judge.md   P3 候选对「推不推」判断（prism JudgeProvider 的 system prompt）

追问是「带追问的原文」直出，不生成话术，故无追问提示词。
默认内容内置在 prism 包里；落盘文件存在则覆盖，删除则回退默认。
MCP 子进程每次新建时按落盘文件读取，故保存后即时生效，无需重启。
"""
from __future__ import annotations

from pathlib import Path

from app.core.config import settings

PROMPTS = {
    "dig": {
        "file": "dig.md",
        "label": "挖掘提炼提示词",
        "description": "原料 → 结构化记忆条目。决定提炼口径、两个 bit、出处与原子事实规则。",
    },
    "judge": {
        "file": "judge.md",
        "label": "候选判断提示词（Judge）",
        "description": "P3 候选对「值不值得推给机主看」。只决定推不推，绝不决定合不合。",
    },
}


def prompts_dir() -> Path:
    """提示词落盘根：数据目录下 prompts/；数据目录未配则用后端 cwd 的 data/prism。"""
    root = Path(settings.PRISM_DATA_DIR) if settings.PRISM_DATA_DIR else Path.cwd() / "data" / "prism"
    d = root / "prompts"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _default_content(key: str) -> str:
    """内置默认：从 prism 包读。"""
    home = Path(settings.PRISM_HOME) if settings.PRISM_HOME else None
    fname = PROMPTS[key]["file"]
    if home:
        p = home / "prompts" / fname
        if p.exists():
            try:
                return p.read_text(encoding="utf-8")
            except OSError:
                pass
    # 兜底：prism 包就在工作区时的相对路径
    here = Path(__file__).resolve().parents[3] / "prism" / "prompts" / fname
    if here.exists():
        try:
            return here.read_text(encoding="utf-8")
        except OSError:
            pass
    return ""


def _item(key: str) -> dict:
    meta = PROMPTS[key]
    path = prompts_dir() / meta["file"]
    custom = path.exists()
    content = path.read_text(encoding="utf-8") if custom else _default_content(key)
    return {
        "key": key,
        "label": meta["label"],
        "description": meta["description"],
        "file": meta["file"],
        "content": content,
        "source": "custom" if custom else "default",
        "default_content": _default_content(key),
    }


def list_prompts() -> dict:
    return {"items": [_item(k) for k in PROMPTS], "dir": str(prompts_dir())}


def save_prompt(key: str, content: str) -> dict:
    if key not in PROMPTS:
        raise KeyError(key)
    path = prompts_dir() / PROMPTS[key]["file"]
    path.write_text(content, encoding="utf-8")
    return _item(key)


def reset_prompt(key: str) -> dict:
    if key not in PROMPTS:
        raise KeyError(key)
    path = prompts_dir() / PROMPTS[key]["file"]
    if path.exists():
        path.unlink()
    return _item(key)


def get_prompt_path(key: str) -> Path | None:
    """给 MCP 子进程用：仅当自定义文件存在时返回路径，否则 None（用内置默认）。"""
    path = prompts_dir() / PROMPTS[key]["file"]
    return path if path.exists() else None
