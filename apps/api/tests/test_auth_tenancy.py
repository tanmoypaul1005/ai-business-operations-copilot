import httpx

from tests.conftest import BASE, make_client


async def test_auth_cookies_csrf_and_refresh_rotation(alice):
    assert (await make_client().get("/api/v1/auth/me")).status_code == 401
    # cookie auth without the CSRF header is rejected
    bare = httpx.AsyncClient(base_url=BASE, cookies=dict(alice.cookies))
    assert (await bare.post("/api/v1/organizations", json={"name": "x"})).status_code == 403

    old = alice.cookies.get("refresh_token")
    assert (await alice.post("/api/v1/auth/refresh")).status_code == 200
    assert alice.cookies.get("refresh_token") != old
    # replaying the rotated token revokes the whole session
    csrf = alice.cookies.get("csrf_token")
    replay = await bare.post("/api/v1/auth/refresh", headers={"x-csrf-token": csrf},
                             cookies={"refresh_token": old, "csrf_token": csrf})
    assert replay.status_code == 401
    assert (await alice.get("/api/v1/auth/me")).status_code == 401


async def test_logout(alice):
    token = alice.cookies.get("access_token")
    assert (await alice.post("/api/v1/auth/logout")).status_code == 200
    stale = httpx.AsyncClient(base_url=BASE, cookies={"access_token": token})
    assert (await stale.get("/api/v1/auth/me")).status_code == 401


async def test_cross_organization_access_is_blocked(alice, bob):
    product = (await alice.post("/api/v1/products", json={"sku": "A1", "name": "Secret", "price": 5, "stock": 1})).json()
    kb = (await alice.post("/api/v1/knowledge-bases", json={"name": "private"})).json()
    conv = (await alice.post("/api/v1/conversations", json={})).json()
    agent = (await alice.get("/api/v1/agents")).json()[0]

    assert (await bob.get("/api/v1/products")).json()["total"] == 0
    assert (await bob.delete(f"/api/v1/products/{product['id']}")).status_code == 404
    assert (await bob.get(f"/api/v1/conversations/{conv['id']}")).status_code == 404
    assert (await bob.post(f"/api/v1/agents/{agent['id']}/run", json={"input": "hi"})).status_code == 404
    assert (await bob.delete(f"/api/v1/knowledge-bases/{kb['id']}")).status_code == 404
    assert (await bob.post("/api/v1/rag/search", json={"query": "x", "knowledge_base_ids": [kb["id"]]})).status_code == 404
    assert (await bob.post("/api/v1/conversations", json={"knowledge_base_ids": [kb["id"]]})).status_code == 404
    # claiming another organization's id in the header is refused
    assert (await bob.get("/api/v1/products", headers={"x-org-id": alice.org_id})).status_code == 403


async def test_invitation_and_member_permissions(alice, bob):
    email = (await bob.get("/api/v1/auth/me")).json()["user"]["email"]
    link = (await alice.post("/api/v1/members/invite", json={"email": email})).json()["invite_link"]
    res = await bob.post("/api/v1/invitations/accept", json={"token": link.split("token=")[1]})
    assert res.status_code == 200
    bob.org_id = alice.org_id
    assert (await bob.get("/api/v1/members")).status_code == 200
    assert (await bob.post("/api/v1/members/invite", json={"email": "z@example.com"})).status_code == 403
    assert (await bob.post("/api/v1/mcp-connections", json={"name": "x", "url": "http://x"})).status_code == 403
    owner = next(m for m in (await alice.get("/api/v1/members")).json()["members"] if m["role"] == "ORGANIZATION_OWNER")
    assert (await alice.delete(f"/api/v1/members/{owner['id']}")).status_code == 400  # last owner


async def test_password_reset_does_not_leak_accounts(server):
    res = await make_client().post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert res.json() == {"ok": True}


async def test_guest_can_use_the_app_and_keeps_data_after_registering(server):
    c = make_client()
    assert (await c.post("/api/v1/auth/guest")).status_code == 201
    me = (await c.get("/api/v1/auth/me")).json()
    assert me["user"]["is_guest"]
    assert (await c.post("/api/v1/products", json={"sku": "G1", "name": "Mine", "price": 1, "stock": 1})).status_code == 201
    assert (await c.post("/api/v1/members/invite", json={"email": "z@example.com"})).status_code == 403

    res = await c.post("/api/v1/auth/register", json={
        "email": f"{me['user']['id']}@example.com", "password": "correct-horse-battery", "name": "Real",
        "organization_name": "Kept"})
    assert res.status_code == 201, res.text
    after = (await c.get("/api/v1/auth/me")).json()
    assert not after["user"]["is_guest"] and after["user"]["id"] == me["user"]["id"]
    assert after["organizations"][0]["name"] == "Kept"
    assert (await c.get("/api/v1/products")).json()["total"] == 1
