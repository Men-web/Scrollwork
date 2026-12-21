"""V2 阶段2 验证：投喂 ingest。运行：python v2_stage2_test.py

验证点（对应 21-V2任务书 阶段2 完成标准）：
1. 手动投喂跑通：prism（mock）收到条目、字段符合八格合同
2. 对话带 role_id、日记不带；assistant 侧被压缩、user 原文未动
3. 文件/账本不进 memory__ingest（世界状态当前无表，天然不进）
4. 增量游标：二次投喂 noop；新数据只投新增
5. full=True 全量重投
6. 定时配置在 status 可见
"""
import uuid

from fastapi.testclient import TestClient

from app.main import app
from app.providers.memory_mock import MockMemoryProvider
from app.services.memory_service import memory_service

failures = []


def check(label, cond, detail=""):
    print(f"{'OK ' if cond else 'FAIL'} {label}{('  ' + str(detail)[:160]) if detail else ''}")
    if not cond:
        failures.append(label)


def main():
    tag = uuid.uuid4().hex[:6]
    with TestClient(app) as c:
        # 用干净 mock provider 观察投喂内容
        memory_service.reset()
        mp = MockMemoryProvider()
        memory_service._provider = mp

        # 1. 造数据：一条 role、一个会话、一问一答（assistant 超长）、一篇日记、一个文件、一条账本
        role = c.post("/api/roles", json={"name": "投喂角色-" + tag}).json() if False else None
        # roles 无独立建接口时（V1 未见），直接用会话 role_id 留空也行；这里用消息级 role_id 造法：
        # 通过 session 创建（role_id 可空），再直接塞 role_id 需查接口；退而求其次用 API 建会话 + 聊天
        s = c.post("/api/sessions", json={"name": "投喂会话-" + tag}, ).json()
        sid = s["id"]
        LONG = "助理超长回答开头。" * 200  # 远超过阈值，末尾放标记
        LONG = LONG + "【结尾标记TAIL】"
        c.post(f"/api/sessions/{sid}/chat", json={"content": "用户原文USER-SENTINEL不动"})  # mock reply 短
        # 直接插一条超长 assistant 消息验证压缩（用 ORM）
        from app.db import SessionLocal
        from app.models import Message
        with SessionLocal() as db:
            db.add(Message(session_id=sid, user_id="u_local", role="assistant",
                           content=LONG, role_id="role-" + tag, kind="body"))
            db.commit()

        c.post("/api/records", json={"content": "日记正文DIARY-" + tag, "day": "2026-12-17", "title": "日记标题"})
        up = c.post("/api/files", files={"file": ("x.txt", b"FILE-SENTINEL-DO-NOT-INGEST", "text/plain")}).json()
        c.post("/api/ledger-entries", json={"amount": "10.00", "day": "2026-12-17", "kind": "expense", "category": "测试"})

        # 2. 手动投喂（增量）
        r = c.post("/api/memory/ingest/run", json={"full": True})
        check("投喂接口 200", r.status_code == 200, r.status_code)
        body = r.json()
        check("收到条目 accepted>0", body.get("accepted", 0) > 0, body)
        check("对话数>0", body.get("dialogue", 0) > 0, body)
        check("日记数>0", body.get("diary", 0) > 0, body)

        # 3. 八格合同 + 角色参数 + 压缩
        items = mp._items
        check("条目符合八格", all(
            all(k in it for k in ("text", "kind", "speaker", "role_id", "day", "locator", "revision", "updated_at"))
            for it in items), items[0] if items else None)

        dialogue_items = [it for it in items if it["kind"] == "dialogue_agent"]
        diary_items = [it for it in items if it["kind"] == "diary"]
        check("对话带 role_id", any(it.get("role_id") for it in dialogue_items),
              [it.get("role_id") for it in dialogue_items])
        check("日记不带 role_id", all(it.get("role_id") == "" for it in diary_items),
              [it.get("role_id") for it in diary_items])

        user_items = [it for it in dialogue_items if it["speaker"] == "user"]
        asst_items = [it for it in dialogue_items if it["speaker"] == "assistant"]
        check("user 原文未动", any("用户原文USER-SENTINEL不动" in it["text"] for it in user_items),
              [it["text"][:60] for it in user_items])
        long_item = next((it for it in asst_items if "结尾标记TAIL" in it["text"]), None)
        check("assistant 超长被压缩", long_item is not None and "中间已压缩" in long_item["text"] and len(long_item["text"]) < len(LONG),
              len(long_item["text"]) if long_item else None)
        check("压缩保留结尾", long_item is not None and "结尾标记TAIL" in long_item["text"])

        # 4. 排除项：文件/账本不进
        all_text = "\n".join(it["text"] for it in items)
        check("文件正文未投喂", "FILE-SENTINEL-DO-NOT-INGEST" not in all_text)
        check("无 file/ledger kind", all(it["kind"] in ("dialogue_agent", "diary") for it in items),
              sorted({it["kind"] for it in items}))

        # 5. 增量：二次（full=False）应 noop
        n_before = len(mp._items)
        r2 = c.post("/api/memory/ingest/run", json={"full": False})
        check("二次增量 noop", r2.json().get("status") == "noop", r2.json())
        check("游标未重复投喂", len(mp._items) == n_before, (n_before, len(mp._items)))

        # 6. 新数据只投新增
        n_snapshot = len(mp._items)  # 追加前的数量快照（不能复用 items，它是同一 list 引用）
        c.post("/api/records", json={"content": "新日记NEW-" + tag, "day": "2026-12-18"})
        r3 = c.post("/api/memory/ingest/run", json={"full": False})
        check("新数据被投喂", r3.json().get("diary", 0) == 1, r3.json())
        added = mp._items[n_snapshot:]
        check("只投新增 diary", len(added) == 1 and "新日记NEW-" + tag in added[0]["text"],
              [it["text"][:50] for it in added])

        # 7. status 可见定时配置
        st = c.get("/api/memory/ingest/status").json()
        check("status 含 schedule", "schedule" in st and "hour" in st["schedule"], st)
        check("status 含 dialogue 游标", st.get("dialogue", {}).get("last_created_at") is not None, st.get("dialogue"))

    print("\n=== 结果 ===", "全部通过" if not failures else f"失败: {failures}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
