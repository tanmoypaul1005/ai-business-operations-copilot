import json

from tests.test_features import _order


async def test_fork_replays_from_a_step_without_repeating_side_effects(alice, bob):
    order = await _order(alice)
    agent = next(a for a in (await alice.get("/api/v1/agents")).json() if a["name"].startswith("Order"))
    command = "TOOL update_order_status " + json.dumps({"number": order["number"], "status": "shipped"})
    events = await alice.sse(f"/api/v1/agents/{agent['id']}/run", {"input": command})
    first = events[0][1]["execution_id"]
    await alice.sse(f"/api/v1/executions/{first}/approval", {"approved": True})
    status = f"/api/v1/orders/{order['id']}"
    await alice.patch(status, json={"status": "pending"})

    source = (await alice.get("/api/v1/executions")).json()[0]
    llm = [i for i, s in enumerate(source["steps"]) if s["type"] == "llm"]
    assert len(llm) == 2 and source["steps"][llm[0]]["tool_calls"]
    current = lambda: alice.get("/api/v1/orders")

    # forking before the tool call asks for approval again
    events = await alice.sse(f"/api/v1/executions/{first}/fork", {"step": llm[0]})
    assert events[-1][1]["status"] == "waiting_approval", events
    assert (await current()).json()["items"][0]["status"] == "pending"

    # forking after it reuses the recorded tool result and runs nothing again
    events = await alice.sse(f"/api/v1/executions/{first}/fork", {"step": llm[1], "instructions": "Be brief."})
    assert events[-1][1]["status"] == "completed" and "is now shipped" in events[-1][1]["output"], events
    assert (await current()).json()["items"][0]["status"] == "pending"
    forked = next(e for e in (await alice.get("/api/v1/executions")).json() if e["id"] == events[0][1]["execution_id"])
    assert forked["parent_id"] == first and forked["overrides"] == {"instructions": "Be brief."}

    assert (await bob.post(f"/api/v1/executions/{first}/fork", json={"step": llm[0]})).status_code == 404
    assert (await alice.post(f"/api/v1/executions/{first}/fork", json={"step": 99})).status_code == 400


async def test_sample_data_is_idempotent(alice):
    for _ in range(2):
        assert (await alice.post("/api/v1/demo/sample-data")).status_code == 200
    assert (await alice.get("/api/v1/orders")).json()["total"] == 1
