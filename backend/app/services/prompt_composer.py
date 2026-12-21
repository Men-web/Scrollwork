"""System prompt 组装（唯一实现）：四段 + 会话角色提示词 + 记忆注入。

设计要点：
- 四段按 order 排序拼接，段级 enabled 决定是否注入（D34/D36）。
- role 段可被"会话级角色提示词"覆盖（D23 v4 人设=会话；D42 角色段随人设变）。
- 角色维度（D42）：只有 role 段随会话变；system/memory/tool 三段所有角色共用
  （breakdown.scope 标注，供前端可视化）。
- tool 段（D37）：**只放使用规则，不放工具清单**——工具定义由 dsh 自动发给模型，
  写进段里会重复。当前启用的工具清单放在返回值的 enabled_tools，仅供前端预览展示，
  不进入最终 text；工具条目级开关/描述仍可编辑、可分会话（D35）。
- memory 段（D21 v2/D90）：填入阶段3 攒的注入文本，段模板有 {memory} 占位符则替换、否则追加。
- 返回 text + breakdown + enabled_tools，供前端"最终拼接预览"可视化。
"""
from __future__ import annotations

SEG_LABEL = {"system": "系统提示词", "role": "角色提示词", "memory": "记忆", "tool": "工具"}

# D42：只有角色段随人设切换，其余三段所有角色共用
SEG_SCOPE = {"role": "session", "system": "shared", "memory": "shared", "tool": "shared"}


def _enabled_tools(tools: list) -> list[dict]:
    """当前启用的工具清单（D37：仅供预览，不写进 system prompt）。"""
    rows = []
    for t in sorted(tools or [], key=lambda x: (getattr(x, "order", 0), getattr(x, "id", ""))):
        if not getattr(t, "enabled", False):
            continue
        row = {
            "tool_key": getattr(t, "tool_key", ""),
            "name": getattr(t, "name", ""),
            "description": getattr(t, "description", "") or "",
        }
        sid = getattr(t, "session_id", None)
        if sid:
            row["session_id"] = sid
        rows.append(row)
    return rows


def compose_system(segments: list, *, role_prompt: str | None = None, tools: list | None = None,
                   memory_text: str | None = None) -> dict:
    """组装最终 system prompt。

    segments: PromptSegment 列表（任意顺序）
    role_prompt: 会话级角色提示词（非空且非空白时覆盖全局 role 段）
    tools: AgentTool 列表（通用 + 当前会话专属，已由调用方过滤）；仅用于预览清单，不进 text（D37）
    memory_text: 阶段3 被动注入文本；填入 memory 段。段模板里的
      {memory} 占位符会被替换；无占位符则追加到段内容后。空串/None 不注入。
    """
    breakdown = []
    for s in sorted(segments, key=lambda x: x.order):
        stype = s.segment_type
        enabled = bool(s.enabled)
        source = "global"
        content = s.content or ""

        if stype == "role" and role_prompt and role_prompt.strip():
            content = role_prompt.strip()
            source = "session"

        if stype == "memory" and memory_text and memory_text.strip():
            if "{memory}" in content:
                content = content.replace("{memory}", memory_text.strip())
            else:
                content = (content.strip() + "\n\n" + memory_text.strip()).strip() if content.strip() else memory_text.strip()
            source = "injected"

        has_content = bool(content.strip())
        breakdown.append({
            "segment_type": stype,
            "label": SEG_LABEL.get(stype, stype),
            "enabled": enabled,
            "injected": enabled and has_content,
            "source": source,
            "scope": SEG_SCOPE.get(stype, "shared"),
            "content": content,
            "order": s.order,
        })

    parts = [b["content"].strip() for b in breakdown if b["injected"]]
    return {
        "text": "\n\n".join(parts),
        "breakdown": breakdown,
        "enabled_tools": _enabled_tools(tools),  # D37：预览用，不进 text
    }


def build_system_prompt(segments: list) -> str:
    """向后兼容旧调用（仅四段、无覆盖）。"""
    return compose_system(segments)["text"]
