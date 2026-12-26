"""Tools available to agents, workflows and the MCP server. All data access is tenant-scoped."""
import ast
import json
import operator
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta

from beanie import PydanticObjectId

from app.core.security import now
from app.llm.base import ToolSpec
from app.mcp import client as mcp_client
from app.models import Customer, McpConnection, Order, Organization, Product
from app.rag.retrieve import retrieve
from app.repositories.tenant import Repo
from app.utils.common import out, search_regex

ORDER_STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled"]


@dataclass
class ToolContext:
    org: Organization
    user_id: str
    knowledge_base_ids: list[str]

    @property
    def org_id(self) -> str:
        return str(self.org.id)


@dataclass
class Tool:
    spec: ToolSpec
    run: Callable[[ToolContext, dict], Awaitable[object]]
    requires_approval: bool = False


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


STR = {"type": "string"}
BUILTIN: dict[str, Tool] = {}


def tool(name: str, description: str, params: dict, approval: bool = False):
    def register(fn):
        BUILTIN[name] = Tool(ToolSpec(name, description, params), fn, approval)
        return fn

    return register


def _slim(doc) -> dict:
    return out(doc, "organization_id", "updated_at")


async def _search(model, ctx: ToolContext, query: str, fields: list[str], extra: dict | None = None, limit: int = 20):
    q = dict(extra or {})
    if query:
        q["$or"] = [{f: search_regex(query)} for f in fields]
    return [_slim(d) for d in await Repo(model, ctx.org_id).find(q).sort("-created_at").limit(limit).to_list()]


@tool("search_knowledge", "Search company documents and policies.", _obj({"query": STR}, ["query"]))
async def search_knowledge(ctx: ToolContext, a: dict):
    if not ctx.knowledge_base_ids:
        return "No knowledge base is connected to this agent."
    hits = await retrieve(ctx.org, ctx.user_id, ctx.knowledge_base_ids, a["query"])
    return [{"source": h["filename"], "page": h.get("page"), "text": h["text"]} for h in hits]


@tool("search_products", "Search products by name, SKU or category. Includes price and stock.",
      _obj({"query": STR}))
async def search_products(ctx: ToolContext, a: dict):
    return await _search(Product, ctx, a.get("query", ""), ["name", "sku", "category", "description"])


@tool("check_availability", "Check stock for a product SKU.", _obj({"sku": STR}, ["sku"]))
async def check_availability(ctx: ToolContext, a: dict):
    p = await Repo(Product, ctx.org_id).find_one({"sku": str(a["sku"])})
    return {"sku": p.sku, "name": p.name, "stock": p.stock, "available": p.stock > 0} if p else "Product not found"


@tool("search_orders", "Search orders by order number or customer name, optionally filtered by status.",
      _obj({"query": STR, "status": {"type": "string", "enum": ORDER_STATUSES}}))
async def search_orders(ctx: ToolContext, a: dict):
    extra = {"status": str(a["status"])} if a.get("status") else {}
    return await _search(Order, ctx, a.get("query", ""), ["number", "customer_name"], extra)


@tool("get_order", "Get one order with items and status by order number.", _obj({"number": STR}, ["number"]))
async def get_order(ctx: ToolContext, a: dict):
    order = await Repo(Order, ctx.org_id).find_one({"number": str(a["number"])})
    return _slim(order) if order else "Order not found"


@tool("search_customers", "Search customers by name, email or company.", _obj({"query": STR}, ["query"]))
async def search_customers(ctx: ToolContext, a: dict):
    return await _search(Customer, ctx, a["query"], ["name", "email", "company"])


async def metrics(org_id: str, days: int) -> dict:
    since = now() - timedelta(days=days)
    orders = Repo(Order, org_id)
    match = {"$match": {"ordered_at": {"$gte": since}, "status": {"$ne": "cancelled"}}}
    totals = await orders.aggregate([match, {"$group": {"_id": None, "revenue": {"$sum": "$total"},
                                                       "orders": {"$sum": 1}}}])
    daily = await orders.aggregate([match, {"$group": {
        "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$ordered_at"}},
        "revenue": {"$sum": "$total"}, "orders": {"$sum": 1}}}, {"$sort": {"_id": 1}}])
    top = await orders.aggregate([match, {"$unwind": "$items"}, {"$group": {
        "_id": "$items.name", "quantity": {"$sum": "$items.quantity"},
        "revenue": {"$sum": {"$multiply": ["$items.quantity", "$items.price"]}}}},
        {"$sort": {"revenue": -1}}, {"$limit": 5}])
    by_status = await orders.aggregate([{"$match": {"ordered_at": {"$gte": since}}},
                                        {"$group": {"_id": "$status", "count": {"$sum": 1}}}])
    revenue = totals[0]["revenue"] if totals else 0
    count = totals[0]["orders"] if totals else 0
    return {
        "days": days, "revenue": round(revenue, 2), "orders": count,
        "average_order_value": round(revenue / count, 2) if count else 0,
        "daily": [{"date": d["_id"], "revenue": round(d["revenue"], 2), "orders": d["orders"]} for d in daily],
        "top_products": [{"name": t["_id"], "quantity": t["quantity"], "revenue": round(t["revenue"], 2)} for t in top],
        "by_status": {s["_id"]: s["count"] for s in by_status},
        "customers": await Repo(Customer, org_id).count(),
        "low_stock": [{"sku": p.sku, "name": p.name, "stock": p.stock} for p in
                      await Repo(Product, org_id).find({"stock": {"$lt": 5}}).limit(10).to_list()],
    }


@tool("business_metrics", "Revenue, order count, average order value, daily trend, top products and low stock "
      "for the last N days.", _obj({"days": {"type": "integer", "minimum": 1, "maximum": 365}}))
async def business_metrics(ctx: ToolContext, a: dict):
    return await metrics(ctx.org_id, max(1, min(365, int(a.get("days", 30)))))


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Mod: operator.mod, ast.USub: operator.neg, ast.Pow: operator.pow}


def safe_eval(expression: str) -> float:
    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 10 or abs(left) > 1e6):
                raise ValueError("Exponent too large")
            return _OPS[type(node.op)](left, right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](visit(node.operand))
        raise ValueError("Only arithmetic is supported")

    if len(expression) > 200:
        raise ValueError("Expression too long")
    return visit(ast.parse(expression, mode="eval").body)


@tool("calculator", "Evaluate an arithmetic expression.", _obj({"expression": STR}, ["expression"]))
async def calculator(ctx: ToolContext, a: dict):
    return safe_eval(a["expression"])


@tool("update_order_status", "Change the status of an order. Requires human approval.",
      _obj({"number": STR, "status": {"type": "string", "enum": ORDER_STATUSES}}, ["number", "status"]), approval=True)
async def update_order_status(ctx: ToolContext, a: dict):
    if a["status"] not in ORDER_STATUSES:
        return "Invalid status"
    repo = Repo(Order, ctx.org_id)
    order = await repo.find_one({"number": str(a["number"])})
    if not order:
        return "Order not found"
    await repo.update(order, status=a["status"])
    return f"Order {order.number} is now {order.status}"


def _mcp_tool(conn: McpConnection, t: dict) -> Tool:
    async def run(ctx: ToolContext, a: dict):
        ok, text = await mcp_client.call_tool(conn, t["name"], a, ctx.user_id)
        return text if ok else f"Error: {text}"

    name = f"mcp_{str(conn.id)[-6:]}_{t['name']}"
    name = "".join(c if c.isalnum() or c in "_-" else "_" for c in name)[:64]
    schema = t.get("input_schema") or _obj({})
    return Tool(ToolSpec(name, f"[{conn.name}] {t['description']}"[:1000], schema), run, conn.requires_approval)


async def resolve(org_id: str, names: list[str]) -> dict[str, Tool]:
    """names are builtin tool names or 'mcp:<connection_id>:<tool>'. Returns {function_name: Tool}."""
    result: dict[str, Tool] = {}
    for name in names:
        if name in BUILTIN:
            result[name] = BUILTIN[name]
        elif name.startswith("mcp:"):
            _, conn_id, tool_name = name.split(":", 2)
            conn = None
            if PydanticObjectId.is_valid(conn_id):
                conn = await Repo(McpConnection, org_id).find_one({"_id": PydanticObjectId(conn_id), "enabled": True})
            for t in conn.tools if conn else []:
                if t["name"] == tool_name:
                    built = _mcp_tool(conn, t)
                    result[built.spec.name] = built
    return result


async def execute(tool_obj: Tool, ctx: ToolContext, args: dict) -> tuple[bool, str]:
    try:
        result = await tool_obj.run(ctx, args)
    except Exception as e:  # the model sees the error and can correct itself
        return False, f"Error: {type(e).__name__}: {e}"[:500]
    text = result if isinstance(result, str) else json.dumps(result, default=str)
    return not text.startswith("Error:"), text[:20000]
