import json

from app.rag.evaluate import citation_validity, source_recall, tool_accuracy
from tests.test_features import _order, _wait


def test_deterministic_metrics():
    assert source_recall(["A.md", "b.md"], ["a.md"]) == 0.5
    assert citation_validity("x [1] y [2, 9]", 2) == 2 / 3
    assert citation_validity("no citations", 2) is None
    assert tool_accuracy(["get_order"], ["get_order", "calculator"]) == 0.5


async def test_dataset_import_agent_run_and_isolation(alice, bob):
    order = await _order(alice)
    csv = "question,expected,expected_tools\nTOOL get_order {\"number\": \"%s\"},pending,get_order\n" % order["number"]
    quoted = 'question,expected,expected_tools\n"%s",pending,get_order\n' % csv.split("\n")[1].rsplit(",", 2)[0].replace('"', '""')
    res = await alice.post("/api/v1/evaluation-datasets/import", data={"name": "orders"},
                           files={"file": ("d.csv", quoted.encode(), "text/csv")})
    assert res.status_code == 201, res.text
    dataset = res.json()
    assert dataset["cases"][0]["expected_tools"] == ["get_order"]
    bad = await alice.post("/api/v1/evaluation-datasets/import", data={"name": "x"},
                           files={"file": ("d.json", json.dumps([{"expected": "no question"}]).encode())})
    assert bad.status_code == 400

    agent = next(a for a in (await alice.get("/api/v1/agents")).json() if a["name"].startswith("Order"))
    body = {"name": "r", "target": "agent", "agent_id": agent["id"], "dataset_id": dataset["id"]}
    assert (await bob.post("/api/v1/evaluations", json=body)).status_code == 404
    assert (await alice.post("/api/v1/evaluations", json=body)).status_code == 201
    [run] = await _wait(alice, "/api/v1/evaluations")
    [result] = run["results"]
    assert result["tool_accuracy"] == 1 and result["task_completion"] == 1 and result["passed"], run
    assert run["averages"]["pass_rate"] == 1
    assert (await bob.get(f"/api/v1/evaluations/{run['id']}")).status_code == 404
    assert (await bob.get("/api/v1/evaluation-datasets")).json() == []


async def test_evaluation_never_executes_write_tools(alice):
    order = await _order(alice)
    agent = next(a for a in (await alice.get("/api/v1/agents")).json() if a["name"].startswith("Order"))
    question = 'TOOL update_order_status {"number": "%s", "status": "cancelled"}' % order["number"]
    await alice.post("/api/v1/evaluations", json={"name": "w", "target": "agent", "agent_id": agent["id"],
                                                  "cases": [{"question": question}]})
    [run] = await _wait(alice, "/api/v1/evaluations")
    assert "Simulated" in run["results"][0]["answer"], run
    assert (await alice.get("/api/v1/orders")).json()["items"][0]["status"] == "pending"
