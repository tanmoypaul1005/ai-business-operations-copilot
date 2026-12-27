from fastapi import APIRouter, Depends, HTTPException

from app.core.deps import Ctx, account_only, current_ctx, rate_limit
from app.core.security import encrypt
from app.mcp import client
from app.models import McpConnection, McpExecution
from app.schemas import McpIn, PromptIn, ResourceIn, ToolCallIn
from app.services.orgs import log_activity
from app.utils.common import out

router = APIRouter(prefix="/mcp-connections", tags=["mcp"], dependencies=[Depends(account_only)])


def _out(conn: McpConnection) -> dict:
    return {**out(conn, "auth_token"), "has_token": bool(conn.auth_token)}


async def _check(url: str) -> None:
    try:
        await client.check_url(url)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("")
async def list_connections(ctx: Ctx = Depends(current_ctx)):
    return [_out(c) for c in await ctx.repo(McpConnection).find().to_list()]


@router.post("", status_code=201)
async def create(body: McpIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    await _check(body.url)
    data = body.model_dump()
    data["auth_token"] = encrypt(body.auth_token) if body.auth_token else ""
    conn = await ctx.repo(McpConnection).add(**data)
    await client.discover(conn)
    await log_activity(ctx.org_id, ctx.user_id, "mcp.connected", body.name)
    return _out(conn)


@router.put("/{conn_id}")
async def update(conn_id: str, body: McpIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    repo = ctx.repo(McpConnection)
    conn = await repo.get(conn_id)
    await _check(body.url)
    data = body.model_dump()
    if body.auth_token:
        data["auth_token"] = encrypt(body.auth_token)
    elif body.url == conn.url:
        data.pop("auth_token")  # keep the stored token; never carry it to a different URL
    await repo.update(conn, **data)
    await client.discover(conn)
    return _out(conn)


@router.delete("/{conn_id}")
async def delete(conn_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    await ctx.repo(McpConnection).delete(conn_id)
    return {"ok": True}


@router.post("/{conn_id}/refresh")
async def refresh(conn_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    conn = await ctx.repo(McpConnection).get(conn_id)
    await client.discover(conn)
    return _out(conn)


async def _usable(ctx: Ctx, conn_id: str) -> McpConnection:
    ctx.require_admin()
    await rate_limit(f"mcp:{ctx.user_id}", 60)
    conn = await ctx.repo(McpConnection).get(conn_id)
    if not conn.enabled:
        raise HTTPException(400, "Connection is disabled")
    return conn


@router.post("/{conn_id}/call")
async def call(conn_id: str, body: ToolCallIn, ctx: Ctx = Depends(current_ctx)):
    ok, result = await client.call_tool(await _usable(ctx, conn_id), body.tool, body.arguments, ctx.user_id)
    return {"ok": ok, "result": result}


@router.post("/{conn_id}/resource")
async def resource(conn_id: str, body: ResourceIn, ctx: Ctx = Depends(current_ctx)):
    conn = await _usable(ctx, conn_id)
    try:
        return {"result": await client.read_resource(conn, body.uri)}
    except Exception as e:
        raise HTTPException(502, client.describe(e))


@router.post("/{conn_id}/prompt")
async def prompt(conn_id: str, body: PromptIn, ctx: Ctx = Depends(current_ctx)):
    conn = await _usable(ctx, conn_id)
    try:
        return {"result": await client.get_prompt(conn, body.name, body.arguments)}
    except Exception as e:
        raise HTTPException(502, client.describe(e))


@router.get("/executions")
async def history(ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    items = await ctx.repo(McpExecution).find().sort("-created_at").limit(100).to_list()
    return [out(e) for e in items]
