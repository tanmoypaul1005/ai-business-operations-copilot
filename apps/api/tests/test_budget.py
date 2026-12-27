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


async def test_guest_daily_limit_survives_a_new_organization(server, monkeypatch):
    monkeypatch.setattr(get_settings(), "guest_daily_tokens", 1)
    guest = make_client()
    assert (await guest.post("/api/v1/auth/guest")).status_code == 201
    assert "error" not in await _say(guest, "first")
    guest.org_id = (await guest.post("/api/v1/organizations", json={"name": "another"})).json()["id"]
    assert "error" in await _say(guest, "second")
