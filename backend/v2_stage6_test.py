"""V2 阶段6专项：备份归档（D30/D45/D46）。

覆盖：
1. 手动触发 → 全业务表 ZIP 快照（manifest + data）
2. 全业务表覆盖：会话/消息、记忆投喂状态、日记/收藏/账本、提示词/人设
3. 滚动保留最近 N 份，超出删最旧
4. 读回详情 / 下载 / 删除单份
5. 恢复：改库 → 恢复 → 数据还原；恢复前留安全绳快照
6. 恢复需显式 confirm
7. API 端到端（status / run / list / detail / download / delete / restore）
"""
import json
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Message, Record, Session as SessionModel
from app.services import backup_service

ok = 0


def check(name, cond, detail=""):
    global ok
    if cond:
        ok += 1
        print(f"  [OK] {name}")
    else:
        print(f"  [FAIL] {name}  {detail}")
        raise AssertionError(name)


def cleanup(sid=None):
    """清掉本次及历史验证写入的数据（恢复会把它们带回来，须显式删）。"""
    with SessionLocal() as db:
        q = db.query(SessionModel).filter(SessionModel.name == "备份验证会话")
        for s in q.all():
            db.query(Message).filter(Message.session_id == s.id).delete()
            db.delete(s)
        if sid:
            db.query(Message).filter(Message.session_id == sid).delete()
        db.query(Record).filter(Record.title == "备份日记").delete()
        db.commit()


def seed_data():
    """造一点可验证的会话/消息/日记。"""
    with SessionLocal() as db:
        s = SessionModel(user_id=settings.DEFAULT_USER_ID, name="备份验证会话")
        db.add(s)
        db.flush()
        db.add_all([
            Message(session_id=s.id, user_id=settings.DEFAULT_USER_ID, role="user", content="备份前的一句话"),
            Message(session_id=s.id, user_id=settings.DEFAULT_USER_ID, role="assistant", content="好的我记住了"),
        ])
        db.add(Record(user_id=settings.DEFAULT_USER_ID, title="备份日记", content="原文", day="2026-12-18"))
        db.commit()
        return s.id


def main():
    # 用临时目录 + 小保留数，避免污染真实备份与真实库
    tmp = tempfile.mkdtemp(prefix="va_backup_test_")
    settings.BACKUP_DIR = tmp
    settings.BACKUP_KEEP = 3

    cleanup()  # 先清历史验证残留，保证幂等
    sid = seed_data()
    with SessionLocal() as db:
        msg_before = db.query(Message).filter(Message.session_id == sid).count()

    with TestClient(app) as client:
        print("1. 状态自述")
        st = client.get("/api/backup/status").json()
        assert st["trigger"] == "manual" and st["keep"] == 3, st
        print("   ", st)

        print("2. 手动触发生成快照")
        r1 = client.post("/api/backup/run").json()
        assert r1["total_rows"] > 0 and "sessions" in r1["table_counts"], r1
        assert "messages" in r1["table_counts"] and "records" in r1["table_counts"], r1
        # 记忆投喂状态 + 提示词/人设配置四类都在
        for t in ["memory_ingest_cursors", "memory_injections", "followup_tasks",
                  "prompt_segments", "agent_configs", "agent_tools", "roles",
                  "favorites", "ledger_entries"]:
            assert t in r1["table_counts"], (t, r1["table_counts"])
        print("    总行数", r1["total_rows"], "表数", len(r1["table_counts"]))

        print("3. 列表倒序 + 详情读回")
        lst = client.get("/api/backup/list").json()
        assert lst["count"] == 1 and lst["items"][0]["id"] == r1["id"], lst
        det = client.get(f"/api/backup/{r1['id']}").json()
        assert det["manifest"]["format_version"] == 1, det
        assert any(s.get("id") == sid for s in det["sample"]), det["sample"]
        print("    详情会话预览", len(det["sample"]), "条")

        print("4. 下载 ZIP")
        dl = client.get(f"/api/backup/{r1['id']}/download")
        assert dl.status_code == 200 and dl.headers["content-type"].startswith("application/zip"), dl.status_code
        import zipfile, io
        zf = zipfile.ZipFile(io.BytesIO(dl.content))
        assert set(["manifest.json", "data.json"]).issubset(set(zf.namelist())), zf.namelist()
        print("    下载字节", len(dl.content))

        print("5. 滚动保留最近 3 份")
        for _ in range(4):
            client.post("/api/backup/run")
        lst2 = client.get("/api/backup/list").json()
        assert lst2["count"] == 3, lst2
        print("    保留份数", lst2["count"])

        print("6. 恢复需 confirm")
        target = lst2["items"][0]["id"]
        no = client.post(f"/api/backup/{target}/restore", json={"confirm": False})
        assert no.status_code == 400, (no.status_code, no.text)

        print("7. 删数据 → 恢复 → 还原 + 安全绳")
        with SessionLocal() as db:
            db.query(Message).filter(Message.session_id == sid).delete()
            db.query(Record).filter(Record.title == "备份日记").delete()
            db.commit()
            assert db.query(Message).filter(Message.session_id == sid).count() == 0
        before_restore = client.get("/api/backup/list").json()["count"]
        res = client.post(f"/api/backup/{target}/restore", json={"confirm": True}).json()
        assert res["restored"] is True and res["safety_backup"], res
        with SessionLocal() as db:
            after = db.query(Message).filter(Message.session_id == sid).count()
            rec = db.query(Record).filter(Record.title == "备份日记").count()
        assert after == msg_before, (after, msg_before)
        assert rec == 1, rec
        # 安全绳让份数 +1（随后 prune 仍维持 <= keep）
        after_list = client.get("/api/backup/list").json()["count"]
        assert after_list >= before_restore, (before_restore, after_list)
        print("    还原消息", after, "条；安全绳", res["safety_backup"])

        print("8. 删除单份")
        d = client.delete(f"/api/backup/{target}")
        assert d.status_code == 200 and d.json()["deleted"] is True, d.text
        assert client.get(f"/api/backup/{target}").status_code == 404

    cleanup(sid)
    print("\n阶段6专项：全部通过（8 大项）")


if __name__ == "__main__":
    main()
