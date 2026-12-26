"""MCP server (Streamable HTTP) exposing this organization's read-only business tools.
Authenticate with an API token from Settings: Authorization: Bearer cpk_..."""
import json
from contextvars import ContextVar

from beanie import PydanticObjectId
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse

from app.agents import tools as toolkit
from app.core.security import token_hash
from app.models import ApiToken, KnowledgeBase, Organization
from app.repositories.tenant import Repo


# static resources cannot take a Context, so RequireToken keeps the header here
_auth_header: ContextVar[str] = ContextVar("mcp_auth_header", default="")


async def authenticate(header: str) -> ApiToken | None:
    if not header.startswith("Bearer "):
        return None
    return await ApiToken.find_one({"token_hash": token_hash(header[7:])})


async def _context(header: str) -> toolkit.ToolContext:
    token = await authenticate(header)
    if not token:
        raise ValueError("Unauthorized")
    org = await Organization.get(PydanticObjectId(token.organization_id))
    kbs = await Repo(KnowledgeBase, token.organization_id).find().to_list()
    return toolkit.ToolContext(org, token.created_by, [str(k.id) for k in kbs])


async def _call(ctx: Context, name: str, args: dict) -> str:
    ok, text = await toolkit.execute(toolkit.BUILTIN[name], await _context((ctx.headers or {}).get("authorization", "")), args)
    if not ok:
        raise ValueError(text)
    return text


def build_server() -> MCPServer:
    server = MCPServer("ai-business-copilot", instructions="Read-only access to products, orders and documents.")

    @server.tool(description="Search products by name, SKU or category")
    async def search_products(query: str, ctx: Context) -> str:
        return await _call(ctx, "search_products", {"query": query})

    @server.tool(description="Get an order by number")
    async def get_order(number: str, ctx: Context) -> str:
        return await _call(ctx, "get_order", {"number": number})

    @server.tool(description="Search company documents")
    async def search_knowledge(query: str, ctx: Context) -> str:
        return await _call(ctx, "search_knowledge", {"query": query})

    @server.tool(description="Sales metrics for the last N days")
    async def business_metrics(ctx: Context, days: int = 30) -> str:
        return await _call(ctx, "business_metrics", {"days": days})

    @server.resource("copilot://knowledge-bases", description="Knowledge bases in the organization")
    async def knowledge_bases() -> str:
        context = await _context(_auth_header.get())
        kbs = await Repo(KnowledgeBase, context.org_id).find().to_list()
        return json.dumps([{"name": k.name, "description": k.description} for k in kbs])

    @server.prompt(description="Draft a reply to a customer about an order")
    def support_reply(order_number: str, question: str) -> str:
        return (f"Look up order {order_number} with the get_order tool, then draft a short, polite reply to this "
                f"customer question, using only retrieved facts:\n{question}")

    return server


class RequireToken:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            header = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            if not await authenticate(header):
                return await JSONResponse({"error": "invalid_token"}, 401,
                                          {"WWW-Authenticate": "Bearer"})(scope, receive, send)
            _auth_header.set(header)
        await self.app(scope, receive, send)


def create_app():
    """Returns (server, asgi_app). The server's session manager must run inside the FastAPI lifespan."""
    server = build_server()
    app = server.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True,
        # bearer tokens (not cookies or network position) protect this endpoint
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False))
    return server, RequireToken(app)
