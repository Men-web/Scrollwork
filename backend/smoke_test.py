"""端到端冒烟测试（进程内，不需起服务）。运行：python smoke_test.py"""
from pathlib import Path

from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app


def main():
    # 可重复运行：若库已存在，用唯一后缀避免唯一约束冲突（不删任何文件）
    import uuid
    global _TAG_SUFFIX
    _TAG_SUFFIX = uuid.uuid4().hex[:6]

    failures = []

    def check(label, resp, expect=200):
        ok = resp.status_code == expect
        print(f"{'OK ' if ok else 'FAIL'} {label}: {resp.status_code} {str(resp.json())[:120]}")
        if not ok:
            failures.append(label)
        return resp

    with TestClient(app) as c:  # with 触发 lifespan -> init_db()
        check("health", c.get("/health"))

        r = check("建日记", c.post("/api/records", json={"content": "今天天气好", "day": "2026-12-16", "title": "随手记"}), 201)
        rid = r.json()["id"]
        check("日记列表", c.get("/api/records"))
        check("改日记", c.patch(f"/api/records/{rid}", json={"content": "改过的正文"}))

        t = check("建标签", c.post("/api/favorite-tags", json={"name": "灵感-" + _TAG_SUFFIX}), 201).json()
        check("建收藏", c.post("/api/favorites", json={"kind": "text", "content": "一条想法", "tag_ids": [t["id"]]}), 201)
        check("按标签筛", c.get("/api/favorites", params={"tag_id": t["id"]}))

        d = check("建账户维度", c.post("/api/ledger-dimensions", json={"name": "账户-" + _TAG_SUFFIX}), 201).json()
        dio = check("建收支维度", c.post("/api/ledger-dimensions", json={"name": "收支-" + _TAG_SUFFIX}), 201).json()
        v = check("建微信值", c.post("/api/ledger-dimension-values", json={"dimension_id": d["id"], "name": "微信", "initial_balance": "100.00"}), 201).json()
        inc = check("建收入值", c.post("/api/ledger-dimension-values", json={"dimension_id": dio["id"], "name": "收入"}), 201).json()
        exp = check("建支出值", c.post("/api/ledger-dimension-values", json={"dimension_id": dio["id"], "name": "支出"}), 201).json()
        check("记收入", c.post("/api/ledger-entries", json={"amount": "50.50", "day": "2026-12-16", "kind": "income", "category": "工资", "tag_values": {d["id"]: v["id"], dio["id"]: inc["id"]}}), 201)
        check("记支出", c.post("/api/ledger-entries", json={"amount": "20.25", "day": "2026-12-16", "kind": "expense", "category": "餐饮", "tag_values": {d["id"]: v["id"], dio["id"]: exp["id"]}}), 201)
        bal = check("余额", c.get("/api/ledger/balance", params={"dimension_id": d["id"]}))
        b = bal.json()[0]["balance"]
        assert b == "130.25", f"余额算错: {b}"
        check("统计", c.get("/api/ledger/stats", params={"day_from": "2026-12-01", "day_to": "2026-12-31", "group_by": "month"}))

        s = check("建会话", c.post("/api/sessions", json={}), 201).json()
        check("聊天", c.post(f"/api/sessions/{s['id']}/chat", json={"content": "你好"}))
        check("消息列表", c.get(f"/api/sessions/{s['id']}/messages"))
        check("提示词段", c.get("/api/prompt-segments"))
        check("agent配置", c.get("/api/agent-config"))

        # 本批新增接口
        check("会话改名", c.patch(f"/api/sessions/{s['id']}", json={"name": "我的会话"}))
        check("助理身份保存", c.patch("/api/agent-config", json={"assistant_name": "小声", "assistant_subtitle": "测试助理"}))
        idcfg = c.get("/api/agent-config").json()
        assert idcfg["assistant_name"] == "小声", f"助理名未存: {idcfg}"
        print("OK  助理身份读回")
        mfav = check("多图收藏", c.post("/api/favorites", json={"kind": "image", "images": ["/api/files/image/a.png", "/api/files/image/b.png"], "title": "两张图"}), 201).json()
        assert len(mfav.get("images", [])) == 2, f"多图收藏失败: {mfav}"
        print("OK  多图收藏读回")

        # 文件上传 + 点名读取（用完不留）
        up = check("上传文件", c.post("/api/files", files={"file": ("note.txt", b"SECRET-SENTINEL-1234", "text/plain")}), 201).json()
        renamed = check("文件改名", c.patch(f"/api/files/{up['id']}", json={"name": "新名字.txt"}))
        assert renamed.json()["name"] == "新名字.txt", f"改名失败: {renamed.json()}"
        print("OK  文件改名读回")
        check("聊天点名文件", c.post(f"/api/sessions/{s['id']}/chat", json={"content": "读一下这个文件", "file_ids": [up["id"]]}))
        msgs = c.get(f"/api/sessions/{s['id']}/messages").json()["items"]
        leaked = any("SECRET-SENTINEL-1234" in m["content"] for m in msgs)
        print(f"{'FAIL' if leaked else 'OK '} 用完不留检查（消息里不含文件正文）")
        if leaked:
            failures.append("用完不留")

    print("\n=== 结果 ===", "全部通过" if not failures else f"失败: {failures}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
