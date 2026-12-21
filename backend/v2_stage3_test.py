"""V2 阶段3 验证：被动注入 + 主动检索参数。

运行：python v2_stage3_test.py
验证点（对应 21-V2任务书 阶段3 完成标准）：
1. 投喂后攒注入文本：run_ingest 成功后写注入缓存、含投喂哨兵
2. 每轮对话带上注入：chat 的 system prompt 含注入文本（spy agent 捕获）
3. memory 段注入：preview 的 memory 段 injected + 文本含注入
4. 攒注入调 query：出处默认关、带 day_from（侧重近期）
5. 手动重攒 + 关开关不注入
6. 主动检索：role_id / day_from / 出处开关语义
"""
import uuid

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.providers.memory_mock import MockMemoryProvider
from app.services.agent_service import agent_service
from app.services.memory_service import memory_service

failures = []
TAG = uuid.uuid4().hex[:6]
SENTINEL = f"INJ3SENTINEL{TAG}"


def check(label, cond, detail=""):
    print(f"{'OK ' if cond else 'FAIL'} {label}{('  ' + str(detail)[:180]) if detail else ''}")
    if not cond:
        failures.append(label)


class SpyAgent:
    def __init__(self):
        self.systems = []

    def reply(self, *, session_id, messages, system_prompt, max_output_tokens=None):
        self.systems.append(system_prompt)
        return "[spy] ok"


def main():
    with TestClient(app) as c:
        # 清掉历史测试残留业务数据：否则按近期倒序攒注入时 top_k 被旧数据占满，
        # 本测试的哨兵日记进不了注入（这不是实现问题，是测试库隔离问题）。
        from app.db import SessionLocal
        from app.models import (Message, Record, Session as SessionModel, File,
                                Favorite, FavoriteTagLink, LedgerEntry, LedgerEntryTagValue,
                                IngestCursor)
        with SessionLocal() as d:
            for m in (Message, FavoriteTagLink, Favorite, LedgerEntryTagValue, LedgerEntry,
                      File, Record, SessionModel, IngestCursor):
                d.query(m).delete()
            d.commit()

        # 干净 mock + seed 演示数据（可演示模式由 service 注入），观察 query 入参
        memory_service.reset()
        mp = MockMemoryProvider()
        mp.seed_demo()
        memory_service._provider = mp

        # 1) 投喂一条独特日记 → run_ingest 成功后重攒注入
        c.post("/api/records", json={"content": SENTINEL, "day": "2026-12-17", "title": "注入测试"})
        r = c.post("/api/memory/ingest/run", json={"full": True})
        check("投喂接口 200", r.status_code == 200, r.status_code)
        check("返回注入条数>0", r.json().get("injection_items", 0) > 0, r.json())

        # 2) 注入缓存内容
        inj = c.get("/api/memory/injection").json()
        check("注入开关开", inj.get("enabled") is True, inj)
        check("注入文本非空", bool(inj.get("text", "").strip()), inj)
        check("注入条数>0", inj.get("item_count", 0) > 0, inj)
        check("注入含投喂哨兵", SENTINEL in inj.get("text", ""), (inj.get("text") or "")[:300])

        # 3) 攒注入那次 query：query="" + 出处默认关 + day_from 侧重近期
        builds = [x for x in mp.query_log if x.get("query") == ""]
        check("攒注入调过 query", len(builds) >= 1, len(builds))
        check("攒注入出处默认关", all(x["include_provenance"] is False for x in builds),
              builds[-1] if builds else None)
        check("攒注入带 day_from", all(bool(x.get("day_from")) for x in builds),
              builds[-1] if builds else None)

        # 4) chat system 带注入（spy 捕获）
        spy = SpyAgent()
        agent_service._provider = spy
        sess = c.post("/api/sessions", json={"name": "注入验证"}).json()
        c.post(f"/api/sessions/{sess['id']}/chat", json={"content": "你好"})
        check("chat 捕获到 system", len(spy.systems) >= 1, len(spy.systems))
        sysp = spy.systems[-1]
        check("chat system 含注入标记", "以下是关于用户的" in sysp, sysp[:300])
        check("chat system 含投喂哨兵", SENTINEL in sysp, [l for l in sysp.split("\n") if SENTINEL in l][:2])

        # 5) prompt-preview 的 memory 段
        pv = c.get("/api/prompt-preview").json()
        mem = next((b for b in pv["breakdown"] if b["segment_type"] == "memory"), None)
        check("preview 有 memory 段", mem is not None, [b["segment_type"] for b in pv["breakdown"]])
        check("memory 段 injected", mem and mem["injected"], mem)
        check("memory 段 source=injected", mem and mem["source"] == "injected", mem)
        check("preview 文本含注入", "以下是关于用户的" in pv["text"], pv["text"][:200])

        # 6) 手动重攒
        rb = c.post("/api/memory/injection/rebuild", json={"query": ""}).json()
        check("手动重攒 built", rb.get("built") is True, rb)
        check("手动重攒有条目", rb.get("item_count", 0) > 0, rb)

        # 7) 关开关不注入
        settings.MEMORY_INJECTION_ENABLED = False
        spy.systems.clear()
        c.post(f"/api/sessions/{sess['id']}/chat", json={"content": "你好2"})
        check("关开关 system 不含注入", "以下是关于用户的" not in spy.systems[-1], spy.systems[-1][:200])
        settings.MEMORY_INJECTION_ENABLED = True

        # 8) 主动检索语义：day_from 过滤 / 角色命中 / 出处开关
        q1 = mp.query(user_id="u_local", query="膝盖", role_id="健身教练", day_from="2026-12-20")
        check("主动检索 day_from 生效", len(q1["items"]) == 0, q1)
        q2 = mp.query(user_id="u_local", query="膝盖", role_id="健身教练", include_provenance=True)
        check("主动检索角色命中", any("膝盖" in it["text"] for it in q2["items"]), q2)
        check("显式开才带出处", bool(q2["items"]) and "provenance" in q2["items"][0], q2["items"][:1])
        q3 = mp.query(user_id="u_local", query="膝盖", role_id="健身教练")
        check("默认不带出处", bool(q3["items"]) and "provenance" not in q3["items"][0], q3["items"][:1])

    print("\n=== 结果 ===", "全部通过" if not failures else f"失败: {failures}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
