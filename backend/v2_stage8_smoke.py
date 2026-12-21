"""V2 阶段8 联调 + 冒烟验收（任务书 21-V2任务书.md 阶段8，D98）。

走一遍：对话/日记 → 投喂 → 攒注入 → 下轮对话带注入 → 主动检索
       → 4 段提示词含记忆段 → 追问队发出追问。
分层测试只做冒烟（D98）：核心链路跑通即可，不铺全测试体系。

诚实边界（不谎报）：
- agent provider = mock（dsh SDK 未装）；"dsh 主动检索"路径 B 的宿主侧契约可验，
  真实 dsh 子进程挂载 MCP 属部署配置（MEMORY_DSH_ATTACH=false 未开），标 ⚠ 未验。
- "agent 表现受记忆影响"用探针捕获 chat 真正传给 agent 的 system_prompt 验证（含记忆段文本），
  不是只看接口返回值。mock agent 不读 system，故不宣称回复内容受记忆改变。
"""
from __future__ import annotations

import json
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from app.db import SessionLocal
from app.models import (
    FollowupTask, Message, Session as SessionModel, MemoryInjection,
    Record, IngestCursor,
)
from app.services import agent_service as agent_mod
from app.services.memory_service import memory_service

UID = settings.DEFAULT_USER_ID
ok = 0
captured: dict = {}
LEGACY: list[dict] = []


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name}  {detail}")
        raise AssertionError(f"{name}: {detail}")


def clean():
    with SessionLocal() as db:
        for m in (Message, FollowupTask, SessionModel, Record, IngestCursor, MemoryInjection):
            db.query(m).delete()
        db.commit()
    memory_service.reset()
    memory_service._get().seed_demo(user_id=UID)
    memory_service._get().seed_questions()


def seed_business_data():
    """造一轮真实业务数据：一个会话 + 一条用户消息 + 一篇日记（对话/日记来源）。"""
    with SessionLocal() as db:
        sess = SessionModel(user_id=UID, name="冒烟会话")
        db.add(sess)
        db.flush()
        db.add(Message(session_id=sess.id, user_id=UID, role="user",
                       content="我女儿朵朵骑自行车摔了一跤", terminal="pc", kind="body"))
        db.add(Record(user_id=UID, title="冒烟日记",
                      content="周末带朵朵去公园练骑车，她又摔了一跤但没哭。",
                      day="2026-12-17"))
        db.commit()
        return sess.id


def main():
    clean()
    sid = seed_business_data()
    # 探针：捕获 chat 链路真正传给 agent 的 system_prompt
    orig_reply = agent_mod.agent_service.reply

    def spy_reply(**kw):
        captured["system_prompt"] = kw.get("system_prompt", "")
        captured["messages"] = kw.get("messages", [])
        return orig_reply(**kw)

    agent_mod.agent_service.reply = spy_reply
    try:
        with TestClient(app) as c:
            print("\n1) 投喂：对话/日记 → memory__ingest（游标 + 八格）")
            r = c.post("/api/memory/ingest/run", json={}).json()
            print("   ", r)
            check("投喂有 accepted", r["accepted"] >= 2, r)
            check("攒了注入快照", r["injection_items"] > 0, r)
            st = c.get("/api/memory/ingest/status").json()
            check("对话游标已推进", bool(st["dialogue"]["last_created_at"]), st["dialogue"])
            check("日记游标已推进", bool(st["diary"]["last_created_at"]), st["diary"])

            print("\n2) 攒注入：每轮对话注入的 memory 段文本已落缓存")
            inj = c.get("/api/memory/injection").json()
            check("注入已启用", inj["enabled"] is True, inj)
            check("注入文本非空", inj["chars"] > 0 and "长期记忆" in inj["text"], inj)
            inj_text = inj["text"]

            print("\n3) 4 段提示词含记忆段（可视化 breakdown）")
            pv = c.get("/api/prompt-preview", params={"session_id": sid}).json()
            segs = {b["segment_type"]: b for b in pv["breakdown"]}
            check("四段齐全", set(segs) == {"system", "role", "memory", "tool"}, list(segs))
            check("memory 段已注入", segs["memory"]["injected"] is True, segs["memory"])
            check("memory 段含注入文本", "长期记忆" in segs["memory"]["content"], segs["memory"]["content"][:80])
            check("最终拼接含记忆", "长期记忆" in pv["text"], pv["text"][:120])
            check("启用工具含 memory__query",
                  any(t["tool_key"] == "memory__query" for t in pv["enabled_tools"]),
                  pv["enabled_tools"])

            print("\n4) 下轮对话带注入（探针捕获 chat 的 system_prompt）")
            chat = c.post(f"/api/sessions/{sid}/chat", json={"content": "还记得朵朵骑车的事吗"}).json()
            check("chat 正常返回", "message" in chat, chat)
            sp = captured.get("system_prompt", "")
            check("agent 收到 4 段 system", "长期记忆" in sp, sp[:150])
            check("注入文本进 system_prompt", inj_text.split("\n")[1][:12] in sp, sp[:200])
            check("历史消息传入 agent",
                  any("骑自行车摔了一跤" in m.get("content", "") for m in captured.get("messages", [])),
                  captured.get("messages"))
            # 回复内容不受 mock agent 改变，只证明注入进了输入侧（诚实边界）
            LEGACY.append({"item": "agent 回复内容受记忆影响",
                           "status": "⚠ 未验",
                           "why": "AGENT_PROVIDER=mock，mock agent 不读 system；已验注入进 system_prompt 输入侧"})

            print("\n5) 主动检索（宿主侧 memory__query 契约，路径 B 的对接位）")
            q = c.post("/api/memory/query", json={"query": "朵朵 骑车", "top_k": 5}).json()
            check("query 有召回", len(q.get("items", [])) > 0, q)
            check("召回带相关度分", all("score" in it for it in q["items"]), q["items"][:2])
            LEGACY.append({"item": "dsh 子进程主动调 memory__query（路径 B 真实链路）",
                           "status": "⚠ 未验",
                           "why": "dsh SDK 未装、MEMORY_DSH_ATTACH=false（部署配置未开）；宿主侧契约已验"})

            print("\n6) 追问队发出追问（扫 → 建任务 → 措辞 → trigger 消息）")
            fu = c.post("/api/memory/followup/scan", json={"force": True}).json()
            print("   ", json.dumps(fu, ensure_ascii=False)[:300])
            check("扫到演示信号", fu["scan"]["scanned"] >= 1, fu["scan"])
            check("建了任务", fu["scan"]["created"] >= 1, fu["scan"])
            emitted = fu["emit"]["emitted"] + fu.get("force_emit", {}).get("emitted", [])
            check("发出过追问", len(emitted) >= 1, fu)
            check("话术非空", all(e["wording"] for e in emitted), emitted)
            fl = c.get("/api/memory/followup").json()
            with SessionLocal() as db:
                triggers = db.query(Message).filter(Message.kind == "trigger").count()
            check("trigger 消息落库（App 可见）", triggers >= 1, triggers)
            check("追问任务状态落盘", fl["counts"]["asked"] + fl["counts"]["answered"] >= 1, fl["counts"])

            print("\n7) 健康与遗留记录")
            check("health 正常", c.get("/health").json()["status"] == "ok")
            LEGACY.append({"item": "D95 投喂混乱", "status": "后置(条件触发)",
                           "why": "用户未给真实实例；任务书阶段7 明确'没给就维持待查、不阻塞 V2 完成'"})
            LEGACY.append({"item": "记忆树只增不减隐患", "status": "后置(prism 长期隐患)",
                           "why": "prism 侧未解，见 D98/开放暂缓表"})
            LEGACY.append({"item": "真实模型挖掘质量", "status": "后置(P2)",
                           "why": "prism P2 代码就绪，但真材料未回填、PRISM_LLM_* 未配；见 p2_acceptance.py ⚠ 未验"})

    finally:
        agent_mod.agent_service.reply = orig_reply

    print("\n=== 遗留清单（区分后置 / bug / 未验）===")
    for x in LEGACY:
        print(f"  [{x['status']}] {x['item']}：{x['why']}")
    bugs = [x for x in LEGACY if x["status"] == "bug"]
    print(f"\nV2 阶段8 冒烟：全部通过（{ok} 项）；bug={len(bugs)}，未验={sum(1 for x in LEGACY if '未验' in x['status'])}，"
          f"后置={sum(1 for x in LEGACY if '后置' in x['status'])}")


if __name__ == "__main__":
    main()
