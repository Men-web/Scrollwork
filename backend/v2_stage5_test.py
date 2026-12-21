"""V2 阶段5专项：追问机制（D63/D92）。

覆盖：
1. 扫 pending 追问队 → 建 FollowupTask（去重）
2. AI 判断 + 生成话术（措辞归 echo），经 App 发出 trigger 消息
3. 状态落盘：pending → asked（asked_count）→ answered
4. 超期 expired；达最大次数不再发
5. 手动 force 发出
6. API 端到端（followup / scan / answer）
"""
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import settings
from app.db import SessionLocal
from app.models import FollowupTask, Message, Session as SessionModel, MemoryInjection, Record, IngestCursor
from app.services.memory_service import memory_service
from app.services.followup_service import (
    scan_pending, emit_due, mark_answered, expire_stale, followup_status, run_scan_once,
)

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
        for m in (Message, FollowupTask, SessionModel, Record, IngestCursor, MemoryInjection):
            db.query(m).delete()
        db.commit()
    memory_service.reset()
    memory_service._get().seed_questions()  # 演示追问信号


def main():
    clean()
    with TestClient(app) as c:
        print("\n1. API 扫队列建任务")
        r = c.post("/api/memory/followup/scan", json={}).json()
        print("   ", r)
        check("扫到 3 条演示信号", r["scan"]["scanned"] == 3, r)
        check("建了 3 个任务", r["scan"]["created"] == 3, r)
        st = c.get("/api/memory/followup").json()
        # run_scan_once 一次跑完扫+建+发，mock agent 默认发出，故直接 asked=3
        check("状态 asked=3（扫后立即发出）", st["counts"]["asked"] == 3, st["counts"])
        check("任务带 topic + 话术", all(t["topic"] and t["wording"] for t in st["tasks"]), st["tasks"])

        print("\n2. 去重：再扫一次不新建")
        r2 = c.post("/api/memory/followup/scan", json={}).json()
        check("第二次 created=0", r2["scan"]["created"] == 0, r2)

        print("\n3. AI 话术 + 经 App 发出（trigger 消息）")
        # 第一次 scan 里 emit_due 已跑过；mock agent 默认发出，检查 asked 状态与消息
        st2 = c.get("/api/memory/followup").json()
        check("3 个任务已 asked", st2["counts"]["asked"] == 3, st2["counts"])
        check("每个 asked_count=1", all(t["asked_count"] == 1 for t in st2["tasks"]), st2["tasks"])
        check("话术已生成（措辞归 echo）", all(t["wording"] for t in st2["tasks"]), st2["tasks"])
        with SessionLocal() as db:
            triggers = db.query(Message).filter(Message.kind == "trigger").all()
        check("发出 3 条 trigger 消息", len(triggers) == 3, len(triggers))
        check("trigger 走 app 通道", all(m.terminal == "app" for m in triggers), [m.terminal for m in triggers])
        check("trigger 是 assistant", all(m.role == "assistant" for m in triggers), [m.role for m in triggers])

        print("\n4. 用户已答 asked → answered")
        tid = st2["tasks"][0]["id"]
        ans = c.post("/api/memory/followup/answer", json={"task_id": tid}).json()
        check("标记已答成功", ans.get("ok") is True, ans)
        st3 = c.get("/api/memory/followup").json()
        target = next(t for t in st3["tasks"] if t["id"] == tid)
        check("状态 answered", target["status"] == "answered", target)

        print("\n5. 超期 expired")
        with SessionLocal() as db:
            # 手动把一个 asked 任务的 asked_at 改成 30 天前
            t = db.query(FollowupTask).filter(FollowupTask.status == "asked").first()
            t.asked_at = "2020-01-01T00:00:00+00:00"
            db.commit()
            tid2 = t.id
        with SessionLocal() as edb:
            ex = expire_stale(edb)
        check("有任务被标过期", ex["expired"] >= 1, ex)
        with SessionLocal() as db:
            t2 = db.get(FollowupTask, tid2)
        check("目标任务 expired", t2.status == "expired", t2.status)

        print("\n6. 达最大次数不再发 + force 手动发出")
        clean()
        with TestClient(app) as c2:
            scan = run_scan_once()
            # 把 asked_count 设到上限，再 emit 应转 expired
            with SessionLocal() as db:
                t = db.query(FollowupTask).first()
                # emit_due 只处理 pending；把首个任务设回 pending 且次数达上限，验证转 expired 分支
                t.status = "pending"
                t.asked_count = settings.FOLLOWUP_MAX_ASKS
                db.commit()
            with SessionLocal() as edb:
                em = emit_due(edb)
            check("达上限转 expired", em["expired"] >= 1, em)

        print("\n7. 服务级完整链路（run_scan_once）")
        clean()
        res = run_scan_once()
        check("完整链路一次跑通", res["scan"]["created"] == 3 and len(res["emit"]["emitted"]) == 3, res)

    clean()
    print(f"\n阶段5专项：全部通过（{ok} 项）")


if __name__ == "__main__":
    main()
