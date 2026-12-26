import asyncio
import ipaddress
import socket
import time
from contextlib import asynccontextmanager
from urllib.parse import urlparse

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

from app.core.config import get_settings
from app.core.security import decrypt
from app.models import McpConnection, McpExecution


async def check_url(url: str) -> None:
    """SSRF guard: only http(s), and no private or internal addresses unless explicitly allowed."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL must be http(s)")
    if get_settings().allow_private_mcp:
        return
    if parsed.scheme != "https":
        raise ValueError("MCP servers must use https")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parsed.hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise ValueError("Host could not be resolved") from e
    if any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise ValueError("Private or internal addresses are not allowed")


@asynccontextmanager
async def session(conn: McpConnection):
    await check_url(conn.url)
    headers = {"Authorization": f"Bearer {decrypt(conn.auth_token)}"} if conn.auth_token else {}
    async with httpx2.AsyncClient(headers=headers, timeout=30, follow_redirects=False) as http:
        async with Client(streamable_http_client(conn.url, http_client=http), read_timeout_seconds=60) as client:
            yield client


async def discover(conn: McpConnection) -> None:
    """Refreshes cached tools/resources/prompts and the connection status."""
    try:
        async with session(conn) as client:
            caps = client.server_capabilities
            conn.tools = [{"name": t.name, "description": t.description or "", "input_schema": t.input_schema}
                          for t in (await client.list_tools()).tools] if caps.tools else []
            conn.resources = [{"name": r.name, "uri": str(r.uri), "description": r.description or ""}
                              for r in (await client.list_resources()).resources] if caps.resources else []
            conn.prompts = [{"name": p.name, "description": p.description or "",
                             "arguments": [a.name for a in p.arguments or []]}
                            for p in (await client.list_prompts()).prompts] if caps.prompts else []
        conn.status, conn.error = "connected", ""
    except Exception as e:  # any transport or protocol failure is reported on the connection
        conn.status, conn.error = "error", describe(e)
    await conn.save()


def describe(e: BaseException) -> str:
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return f"{type(e).__name__}: {e}"[:300]


def _text(blocks) -> str:
    return "\n".join(getattr(b, "text", None) or f"[{b.type} content]" for b in blocks)


async def call_tool(conn: McpConnection, tool: str, arguments: dict, user_id: str) -> tuple[bool, str]:
    start = time.perf_counter()
    try:
        async with session(conn) as client:
            res = await client.call_tool(tool, arguments)
        ok, text = not res.is_error, _text(res.content)
    except Exception as e:
        ok, text = False, describe(e)
    await McpExecution(organization_id=conn.organization_id, connection_id=str(conn.id), tool=tool, user_id=user_id,
                       arguments=arguments, ok=ok, result=text[:4000],
                       duration_ms=int((time.perf_counter() - start) * 1000)).insert()
    return ok, text[:20000]


async def read_resource(conn: McpConnection, uri: str) -> str:
    async with session(conn) as client:
        res = await client.read_resource(uri)
    return "\n".join(getattr(c, "text", "[binary]") for c in res.contents)[:20000]


async def get_prompt(conn: McpConnection, name: str, arguments: dict[str, str]) -> str:
    async with session(conn) as client:
        res = await client.get_prompt(name, arguments)
    return "\n".join(f"{m.role}: {_text([m.content])}" for m in res.messages)[:20000]
