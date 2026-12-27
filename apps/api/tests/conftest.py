"""End-to-end tests: a real server against real MongoDB, Redis and Qdrant. Only the LLM is a test double."""
import asyncio
import hashlib
import json
import os
import uuid

os.environ.update(
    ENVIRONMENT="test", MONGODB_DB=f"test_{uuid.uuid4().hex[:8]}", TASKS_INLINE="true", STORAGE_PATH="/tmp/uploads",
    SECRET_KEY="test-secret-key-test-secret-key-123", STORAGE_BACKEND="local", GEMINI_API_KEY="test",
    OPENAI_API_KEY="", SMTP_HOST="", REQUIRE_EMAIL_VERIFICATION="false", SUPERADMIN_EMAILS="",
    EMBEDDING_DIM="64", MCP_ALLOW_PRIVATE_URLS="true",
)
os.environ.setdefault("MONGODB_URI", "mongodb://mongo:27017")
os.environ.setdefault("MONGODB_DNS_SERVERS", "")
os.environ.setdefault("REDIS_URL", "redis://redis:6379/15")

import httpx
import pytest
import uvicorn

from app.llm import registry
from app.llm.base import LLMResult, Provider

PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"


class FakeProvider(Provider):
    """Scripted model: 'TOOL name {json}' in the last user message triggers that tool call once."""

    async def stream(self, messages, model, *, tools=None, temperature=0.7, max_tokens=4096, schema=None):
        last = messages[-1]
        text, calls = "", []
        if schema:
            keys = schema["properties"]
            text = json.dumps({k: ([0] if k == "ranking" else "ok" if k == "notes" else 0.9) for k in keys})
        elif last["role"] == "tool":
            text = f"Result: {last['content']}"
        elif tools and last["content"].startswith("TOOL "):
            _, name, args = last["content"].split(" ", 2)
            calls = [{"id": uuid.uuid4().hex, "name": name, "args": json.loads(args)}]
        elif "<sources>" in messages[0]["content"]:
            text = "Refunds take 14 days [1]. Invented [9]."
        else:
            text = f"echo: {last['content']}"
        if text:
            if "SLOW" in last["content"]:
                for word in ["partial "] * 50:
                    yield "text", word
                    await asyncio.sleep(0.05)
            yield "text", text
        yield "done", LLMResult(text=text, tool_calls=calls, input_tokens=10, output_tokens=5)

    async def embed(self, texts, model, dim, *, query=False):
        vectors = []
        for t in texts:
            v = [0.0] * dim
            for word in t.lower().split():
                v[hashlib.sha256(word.encode()).digest()[0] % dim] += 1
            vectors.append(v if any(v) else [1.0] * dim)
        return vectors, sum(len(t) for t in texts) // 4


registry.PROVIDERS["gemini"] = FakeProvider
registry._build.cache_clear()


@pytest.fixture(scope="session")
async def server():
    from app.core.db import get_redis, sync_mongo
    from app.main import create_app

    srv = uvicorn.Server(uvicorn.Config(create_app(), port=PORT, log_level="warning"))
    task = asyncio.create_task(srv.serve())
    while not srv.started:
        if task.done():
            task.result()
        await asyncio.sleep(0.05)
    if os.environ["REDIS_URL"]:
        await get_redis().flushdb()
    yield
    sync_mongo().drop_database(os.environ["MONGODB_DB"])
    srv.should_exit = True
    await task


@pytest.fixture(autouse=True)
async def fresh_rate_limits(server):
    """All tests share one IP address, so per-IP limits must not carry over between them."""
    from app.core.db import get_db, get_redis

    if os.environ["REDIS_URL"]:
        await get_redis().flushdb()
    else:
        await get_db().rate_limits.delete_many({})


class Client(httpx.AsyncClient):
    org_id = ""

    async def sse(self, url: str, body: dict) -> list[tuple[str, dict]]:
        res = await self.post(url, json=body)
        assert res.status_code == 200, res.text
        events = []
        for block in res.text.strip().split("\n\n"):
            name, data = block.split("\n", 1)
            events.append((name[7:], json.loads(data[6:])))
        return events


def make_client() -> Client:
    async def csrf(request):
        token = client.cookies.get("csrf_token")
        if token:
            request.headers["x-csrf-token"] = token
        if client.org_id and "x-org-id" not in request.headers:
            request.headers["x-org-id"] = client.org_id

    client = Client(base_url=BASE, timeout=30, event_hooks={"request": [csrf]})
    return client


async def signup(org: str = "Acme") -> Client:
    client = make_client()
    res = await client.post("/api/v1/auth/register", json={
        "email": f"{uuid.uuid4().hex[:10]}@example.com", "password": "correct-horse-battery", "name": "Tester",
        "organization_name": org})
    assert res.status_code == 201, res.text
    client.org_id = (await client.get("/api/v1/auth/me")).json()["organizations"][0]["id"]
    return client


@pytest.fixture
async def alice(server):
    c = await signup("Alpha")
    yield c
    await c.aclose()


@pytest.fixture
async def bob(server):
    c = await signup("Beta")
    yield c
    await c.aclose()
