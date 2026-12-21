"""V2 阶段1 验证：记忆 MCP 对接骨架。运行：python v2_stage1_test.py

验证点（对应 21-V2任务书 阶段1 完成标准）：
1. provider 配置为 mock，status 自述一致；切配置不改业务代码（reset 后重新实例化）
2. memory__ingest 八格合同字段齐全（text/kind/speaker/role_id/day/locator/revision/updated_at）
3. memory__query 参数透传：role_id / include_provenance / day_from/day_to / item_ids
4. 路径 A（后端 memory_service）与路径 B（dsh 侧 MCP 工具名映射）工具签名一致
5. pending 追问队占位可调用
6. mock 模式下检索受投喂影响（投喂后能检索到）
"""
import asyncio

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.providers.memory import EIGHT_SLOTS, make_item
from app.providers.memory_mock import MockMemoryProvider
from app.services.memory_service import memory_service

failures = []


def check(label, cond, detail=""):
    print(f"{'OK ' if cond else 'FAIL'} {label}{('  ' + str(detail)) if detail else ''}")
    if not cond:
        failures.append(label)


def main():
    with TestClient(app) as c:
        # 1. status 自述
        st = c.get("/api/memory/status")
        check("memory status 200", st.status_code == 200, st.status_code)
        body = st.json()
        check("provider=mock", body["configured_provider"] == "mock", body)
        check("runtime provider=mock", body["runtime"]["provider"] == "mock", body["runtime"])

    # 重置成干净 mock，直接测 provider（不经 HTTP，验证八格与透传）
    memory_service.reset()
    memory_service._provider = MockMemoryProvider()
    p = memory_service._provider

    # 2. 八格合同
    item = make_item(text="昨天去了杭州", kind="dialogue_agent", speaker="user",
                     role_id="小声", day="2026-12-16", locator="session:s1#m1")
    check("八格字段齐全", all(k in item for k in EIGHT_SLOTS), item)
    check("造条目 role_id 正确", item["role_id"] == "小声")

    # 3. ingest
    r = p.ingest(user_id="u_local", items=[item])
    check("ingest accepted=1", r.get("accepted") == 1, r)
    check("ingest status=ok", r.get("status") == "ok", r)
    check("ingest 日志有记录", len(p.ingest_log) == 1, p.ingest_log)

    # 6. 投喂后能检索到（检索受投喂影响）
    q = p.query(user_id="u_local", query="杭州")
    check("投喂后可检索", len(q["items"]) >= 1, q)
    check("检索命中正文", "杭州" in q["items"][0]["text"], q["items"])

    # 3(续). 出处开关：默认不带 / 显式带
    q0 = p.query(user_id="u_local", query="杭州")
    check("出处默认不带", "provenance" not in q0["items"][0], q0["items"][0])
    q1 = p.query(user_id="u_local", query="杭州", include_provenance=True)
    check("显式开才带出处", "provenance" in q1["items"][0], q1["items"][0])

    # 4. 参数透传（query_log 记录）
    p.query(user_id="u_local", query="杭州", top_k=3, role_id="小声",
            include_provenance=True, item_ids=["session:s1#m1"],
            day_from="2026-12-01", day_to="2026-12-31")
    last = p.query_log[-1]
    for key, val in [
        ("top_k", 3), ("role_id", "小声"), ("include_provenance", True),
        ("item_ids", ["session:s1#m1"]), ("day_from", "2026-12-01"), ("day_to", "2026-12-31"),
    ]:
        check(f"query 透传 {key}", last.get(key) == val, last.get(key))

    # 时间段过滤生效
    r2 = p.query(user_id="u_local", query="杭州", day_from="2026-12-20")
    check("day_from 过滤生效", len(r2["items"]) == 0, r2)

    # 5. pending 占位
    pend = p.pending(owner="u_local", queue="question")
    check("pending 可调用", pend["queue"] == "question" and pend["items"] == [], pend)

    # 4(续). 路径 B：dsh 侧 MCP 工具名映射（memory_mcp 源码签名对齐）
    import inspect
    from app.providers.memory_mcp import McpMemoryProvider
    mcp_ingest = inspect.signature(McpMemoryProvider.ingest).parameters
    mcp_query = inspect.signature(McpMemoryProvider.query).parameters
    base_ingest = inspect.signature(type(p).ingest).parameters
    base_query = inspect.signature(type(p).query).parameters
    check("路径B ingest 签名一致", set(mcp_ingest) == set(base_ingest), f"{set(mcp_ingest)} vs {set(base_ingest)}")
    check("路径B query 签名一致", set(mcp_query) == set(base_query), f"{set(mcp_query)} vs {set(base_query)}")

    # 切配置不改业务代码：切到 mock（显式）后 service 仍工作
    memory_service.reset()
    st2 = memory_service.status()
    check("reset 后重新实例化 mock", st2["provider"] == "mock", st2)

    print("\n=== 结果 ===", "全部通过" if not failures else f"失败: {failures}")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
