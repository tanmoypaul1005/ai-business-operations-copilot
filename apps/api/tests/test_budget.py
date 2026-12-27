from app.core.config import get_settings
from tests.conftest import make_client


async def _say(client, text: str) -> list[str]:
    conv = (await client.post("/api/v1/conversations", json={})).json()
    events = await client.sse(f"/api/v1/conversations/{conv['id']}/stream", {"content": text})
    return [name for name, _ in events]


async def test_monthly_quota_blocks_further_calls(alice):
    assert (await alice.patch("/api/v1/organization", json={"monthly_token_quota": 1})).status_code == 200
    assert "error" not in await _say(alice, "first")  # nothing used yet
    assert "error" in await _say(alice, "second")
    assert (await alice.get("/api/v1/organization")).json()["month_tokens"] == 15


async def test_guest_daily_limit(server, monkeypatch):
    monkeypatch.setattr(get_settings(), "guest_daily_tokens", 1)
    guest = make_client()
    assert (await guest.post("/api/v1/auth/guest")).status_code == 201
    assert "error" not in await _say(guest, "first")
    assert "error" in await _say(guest, "second")


async def test_account_only_features_are_closed_to_guests(server):
    guest = make_client()
    assert (await guest.post("/api/v1/auth/guest")).status_code == 201
    agent = (await guest.get("/api/v1/agents")).json()[0]
    for method, path, body in [
        ("GET", "/mcp-connections", None), ("POST", "/organizations", {"name": "x"}),
        ("PATCH", "/organization", {"monthly_token_quota": 1}), ("POST", "/api-tokens", {"name": "x"}),
        ("PUT", "/organization/provider-key", {"provider": "gemini", "api_key": "k"}),
        ("POST", "/workflows", {"name": "x", "steps": [{"id": "a", "type": "llm", "config": {}}]}),
        ("POST", "/agents", {"name": "x"}), ("DELETE", f"/agents/{agent['id']}", None),
    ]:
        res = await guest.request(method, f"/api/v1{path}", json=body)
        assert res.status_code == 403 and "account" in res.json()["detail"], (path, res.text)
    kb = (await guest.post("/api/v1/knowledge-bases", json={"name": "mine"})).json()
    files = [("files", (f"{i}.txt", b"hello", "text/plain")) for i in range(4)]
    assert (await guest.post(f"/api/v1/knowledge-bases/{kb['id']}/documents", files=files)).status_code == 403
