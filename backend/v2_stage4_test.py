"""V2 阶段4专项：4段提示词完整能力。

覆盖：
1. D36 拖动排序：PATCH order 后按新顺序拼接
2. D37 工具段只放规则不放清单：final text 不含工具 key/描述，enabled_tools 有清单
3. D42 角色维度：breakdown.scope（role=session，其余 shared），role 段被会话覆盖
4. 记忆段注入（阶段3回归）：memory_text 填进 memory 段
5. 段级启停：禁用段不进 text
"""
from fastapi.testclient import TestClient
from sqlalchemy import select
from app.main import app
from app.core.config import settings
from app.db import SessionLocal
from app.models import PromptSegment, AgentTool, Session, Record, IngestCursor, MemoryInjection
from app.services.prompt_composer import compose_system

UID = settings.DEFAULT_USER_ID
ok = 0


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name}  {detail}")
        raise AssertionError(name)


def clean():
    with SessionLocal() as db:
        for m in (AgentTool, Session, Record, IngestCursor):
            db.query(m).delete()
        db.query(MemoryInjection).delete()
        db.commit()
        # 恢复四段默认顺序/内容/启停
        seeds = {
            "system": (0, True, "SYS"),
            "role": (1, True, "ROLE"),
            "memory": (2, True, ""),
            "tool": (3, True, "TOOL_RULE"),
        }
        for s in db.query(PromptSegment).all():
            order, enabled, content = seeds[s.segment_type]
            s.order, s.enabled, s.content = order, enabled, content
        db.commit()


def main():
    clean()
    with TestClient(app) as c:
        # 建会话 + 会话专属工具 + 通用工具
        s = c.post("/api/sessions", json={"name": "S4"}).json()
        sid = s["id"]
        c.post("/api/agent-tools", json={
            "tool_key": "memory__query", "name": "记忆检索", "description": "从长期记忆检索",
            "enabled": True, "order": 0,
        })
        c.post("/api/agent-tools", json={
            "tool_key": "device__light", "name": "控灯", "description": "控制客厅灯",
            "enabled": True, "order": 1, "session_id": sid,
        })
        c.post("/api/agent-tools", json={
            "tool_key": "off__tool", "name": "禁用工具", "description": "不该出现",
            "enabled": False, "order": 2,
        })

        print("\n1. 最终拼接（默认顺序）")
        pv = c.get("/api/prompt-preview", params={"session_id": sid}).json()
        print("   text:", repr(pv["text"][:120]))
        check("text 按 order 拼接 SYS/ROLE/TOOL_RULE", pv["text"].index("SYS") < pv["text"].index("ROLE") < pv["text"].index("TOOL_RULE"), pv["text"])

        print("\n2. D37 工具段只放规则不放清单")
        check("text 不含启用工具 key", "memory__query" not in pv["text"] and "device__light" not in pv["text"], pv["text"])
        check("text 不含工具描述", "从长期记忆检索" not in pv["text"] and "控制客厅灯" not in pv["text"], pv["text"])
        check("text 不含禁用工具", "不该出现" not in pv["text"], pv["text"])
        keys = [t["tool_key"] for t in pv["enabled_tools"]]
        check("enabled_tools 含通用+会话工具", "memory__query" in keys and "device__light" in keys, keys)
        check("enabled_tools 排除禁用工具", "off__tool" not in keys, keys)

        print("\n3. D42 角色维度 scope")
        scopes = {b["segment_type"]: b["scope"] for b in pv["breakdown"]}
        check("role 段随会话", scopes.get("role") == "session", scopes)
        check("system/memory/tool 共用", all(scopes.get(k) == "shared" for k in ("system", "memory", "tool")), scopes)

        print("\n4. 会话角色提示词覆盖 role 段")
        c.patch(f"/api/sessions/{sid}/role-prompt", json={"role_prompt": "你是小墨，爱讲冷笑话。"})
        pv2 = c.get("/api/prompt-preview", params={"session_id": sid}).json()
        check("role 段被会话覆盖", "小墨" in pv2["text"] and "ROLE" not in pv2["text"], pv2["text"][:120])
        rb = next(b for b in pv2["breakdown"] if b["segment_type"] == "role")
        check("role breakdown source=session", rb["source"] == "session", rb)

        print("\n5. D36 拖动排序：把 tool 拖到最前")
        segs = c.get("/api/prompt-segments").json()
        by = {s["segment_type"]: s for s in segs}
        new_order = ["tool", "system", "memory", "role"]
        for i, st in enumerate(new_order):
            c.patch(f"/api/prompt-segments/{by[st]['id']}", json={"order": i})
        segs2 = c.get("/api/prompt-segments").json()
        check("后端顺序已更新", [s["segment_type"] for s in segs2] == new_order, [s["segment_type"] for s in segs2])
        pv3 = c.get("/api/prompt-preview", params={"session_id": sid}).json()
        check("拼接按新顺序（tool 在前）", pv3["text"].index("TOOL_RULE") < pv3["text"].index("SYS"), pv3["text"][:120])

        print("\n6. 段级启停")
        c.patch(f"/api/prompt-segments/{by['system']['id']}", json={"enabled": False})
        pv4 = c.get("/api/prompt-preview", params={"session_id": sid}).json()
        check("禁用 system 后 text 不含 SYS", "SYS" not in pv4["text"], pv4["text"][:120])
        sb = next(b for b in pv4["breakdown"] if b["segment_type"] == "system")
        check("system breakdown injected=False", sb["injected"] is False, sb)
        c.patch(f"/api/prompt-segments/{by['system']['id']}", json={"enabled": True})

        print("\n7. 记忆段注入（阶段3 回归，纯函数级）")
        with SessionLocal() as db:
            segs3 = list(db.scalars(select(PromptSegment)).all())
        r = compose_system(segs3, memory_text="以下是关于用户的长期记忆：测试记忆。")
        check("memory_text 进 text", "测试记忆" in r["text"], r["text"][:160])

    clean()
    print(f"\n阶段4专项：全部通过（{ok} 项）")


if __name__ == "__main__":
    main()
