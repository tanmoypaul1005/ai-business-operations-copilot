import asyncio
import json

from tests.conftest import BASE


async def test_chat_stream_persists_and_cancel(alice):
    conv = (await alice.post("/api/v1/conversations", json={})).json()
    url = f"/api/v1/conversations/{conv['id']}/stream"
    events = await alice.sse(url, {"content": "hello"})
    assert [e for e, _ in events] == ["start", "chunk", "done"]
    saved = (await alice.get(f"/api/v1/conversations/{conv['id']}")).json()
    assert [m["content"] for m in saved["messages"]] == ["hello", "echo: hello"]
    assert saved["title"] == "hello"

    await alice.sse(url, {"content": "changed", "edit_message_id": saved["messages"][0]["id"]})
    await alice.sse(url, {"regenerate": True})
    saved = (await alice.get(f"/api/v1/conversations/{conv['id']}")).json()
    assert [m["content"] for m in saved["messages"]] == ["changed", "echo: changed"]

    async with alice.stream("POST", url, json={"content": "SLOW"}) as res:
        async for line in res.aiter_lines():
            if "partial" in line:
                break  # disconnect mid-stream
    await asyncio.sleep(0.6)
    last = (await alice.get(f"/api/v1/conversations/{conv['id']}")).json()["messages"][-1]
    assert last["status"] == "cancelled" and "partial" in last["content"]


async def _wait(client, path, key="status", done=("completed", "failed")):
    for _ in range(100):
        items = (await client.get(path)).json()
        if items and all(i[key] in done for i in items):
            return items
        await asyncio.sleep(0.1)
    raise AssertionError("timed out")


async def test_document_pipeline_rag_citations_and_evaluation(alice, bob):
    kb = (await alice.post("/api/v1/knowledge-bases", json={"name": "Policies"})).json()
    res = await alice.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", files=[
        ("files", ("policy.md", b"# Refunds\nRefunds are processed within 14 days.", "text/markdown")),
        ("files", ("evil.pdf", b"not a pdf", "application/pdf")),
        ("files", ("run.exe", b"MZ", "application/octet-stream"))])
    assert len(res.json()["documents"]) == 1 and len(res.json()["rejected"]) == 2
    [doc] = await _wait(alice, "/api/v1/documents")
    assert doc["status"] == "completed" and doc["chunk_count"] >= 1, doc

    hits = (await alice.post("/api/v1/rag/search", json={"query": "refunds", "knowledge_base_ids": [kb["id"]],
                                                         "rerank": True})).json()
    assert hits[0]["filename"] == "policy.md"
    conv = (await alice.post("/api/v1/conversations", json={"knowledge_base_ids": [kb["id"]]})).json()
    done = (await alice.sse(f"/api/v1/conversations/{conv['id']}/stream", {"content": "refund time?"}))[-1][1]
    assert "[9]" not in done["content"]  # fabricated citation removed
    assert [c["filename"] for c in done["citations"]] == ["policy.md"]

    await alice.post("/api/v1/evaluations", json={"knowledge_base_id": kb["id"], "name": "e",
                                                  "cases": [{"question": "refund time?", "expected": "14 days"}]})
    [evaluation] = await _wait(alice, "/api/v1/evaluations")
    assert evaluation["averages"]["faithfulness"] == 0.9, evaluation

    assert (await alice.delete(f"/api/v1/documents/{doc['id']}")).status_code == 200
    assert (await alice.post("/api/v1/rag/search", json={"query": "refunds", "knowledge_base_ids": [kb["id"]]})).json() == []


async def _order(client) -> dict:
    await client.post("/api/v1/products", json={"sku": "W1", "name": "Widget", "price": 9.5, "stock": 3})
    customer = (await client.post("/api/v1/customers", json={"name": "Cara", "email": "cara@example.com"})).json()
    return (await client.post("/api/v1/orders", json={"customer_id": customer["id"],
                                                      "items": [{"sku": "W1", "quantity": 2}]})).json()


async def test_agent_tools_and_human_approval(alice):
    order = await _order(alice)
    assert order["total"] == 19
    agent = next(a for a in (await alice.get("/api/v1/agents")).json() if a["name"].startswith("Order"))
    url = f"/api/v1/agents/{agent['id']}/run"

    events = await alice.sse(url, {"input": f'TOOL get_order {{"number": "{order["number"]}"}}'})
    assert events[-1][1]["status"] == "completed" and order["number"] in events[-1][1]["output"]

    command = "TOOL update_order_status " + json.dumps({"number": order["number"], "status": "shipped"})
    events = await alice.sse(url, {"input": command})
    assert events[-1][1]["status"] == "waiting_approval"
    status = lambda: alice.get("/api/v1/orders")
    assert (await status()).json()["items"][0]["status"] == "pending"  # nothing happens before approval
    execution = events[0][1]["execution_id"]
    events = await alice.sse(f"/api/v1/executions/{execution}/approval", {"approved": True})
    assert events[-1][1]["status"] == "completed", events
    assert (await status()).json()["items"][0]["status"] == "shipped"
    again = await alice.post(f"/api/v1/executions/{execution}/approval", json={"approved": True})
    assert again.status_code == 409


async def test_workflow_condition_and_approval(alice):
    await _order(alice)
    workflow = (await alice.post("/api/v1/workflows", json={"name": "report", "steps": [
        {"id": "stock", "type": "tool", "config": {"tool": "search_products", "arguments": {"query": "{{input}}"}}},
        {"id": "check", "type": "condition", "config": {"left": "{{last}}", "operator": "contains", "right": "Widget"}},
        {"id": "ok", "type": "approval", "config": {"message": "Send?"}},
        {"id": "summary", "type": "llm", "config": {"prompt": "Summarise {{steps.stock}}"}},
    ]})).json()
    url = f"/api/v1/workflows/{workflow['id']}/run"
    events = await alice.sse(url, {"input": "Widget"})
    assert events[-1][1]["status"] == "waiting_approval", events
    events = await alice.sse(f"/api/v1/executions/{events[0][1]['execution_id']}/approval", {"approved": True})
    assert events[-1][1]["status"] == "completed" and "echo: Summarise" in events[-1][1]["output"]

    events = await alice.sse(url, {"input": "nothing-matches"})
    assert events[-1][1]["status"] == "completed" and "echo:" not in events[-1][1]["output"]  # stopped early


async def test_mcp_client_and_server_end_to_end(alice, bob):
    await _order(alice)
    token = (await alice.post("/api/v1/api-tokens", json={"name": "mcp"})).json()["token"]
    conn = (await bob.post("/api/v1/mcp-connections", json={
        "name": "alpha", "url": f"{BASE}/mcp", "auth_token": token, "requires_approval": False})).json()
    assert conn["status"] == "connected", conn
    assert {t["name"] for t in conn["tools"]} >= {"search_products", "get_order"}
    assert conn["resources"] and conn["prompts"] and "auth_token" not in conn
    base = f"/api/v1/mcp-connections/{conn['id']}"
    res = (await bob.post(f"{base}/call", json={"tool": "search_products", "arguments": {"query": "Widget"}})).json()
    assert res["ok"] and "Widget" in res["result"], res
    resource = await bob.post(f"{base}/resource", json={"uri": conn["resources"][0]["uri"]})
    assert resource.status_code == 200
    prompt = await bob.post(f"{base}/prompt", json={"name": "support_reply",
                                                    "arguments": {"order_number": "1", "question": "where?"}})
    assert "get_order" in prompt.json()["result"]

    bad = (await bob.post("/api/v1/mcp-connections", json={"name": "bad", "url": f"{BASE}/mcp", "auth_token": "no"})).json()
    assert bad["status"] == "error"


async def test_dashboard_uses_real_records(alice):
    empty = (await alice.get("/api/v1/dashboard")).json()["totals"]
    assert empty["input_tokens"] == 0 and empty["active_agents"] == 3
    conv = (await alice.post("/api/v1/conversations", json={})).json()
    await alice.sse(f"/api/v1/conversations/{conv['id']}/stream", {"content": "hi"})
    data = (await alice.get("/api/v1/dashboard?tz=360")).json()
    assert data["totals"]["input_tokens"] == 10 and data["totals"]["conversations"] == 1
    assert data["usage_trend"][0]["tokens"] == 15
    assert (await alice.get("/api/v1/analytics/business")).json()["orders"] == 0
