import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pymongo.errors import DuplicateKeyError

from app.core.deps import Ctx, current_ctx
from app.core.security import now
from app.models import Customer, Order, Product
from app.schemas import CustomerIn, OrderIn, OrderStatusIn, ProductIn
from app.services.orgs import log_activity
from app.utils.common import out, search_regex

router = APIRouter(tags=["business"])


async def _page(ctx: Ctx, model, q: str, fields: list[str], page: int, size: int, extra: dict | None = None):
    query = dict(extra or {})
    if q:
        query["$or"] = [{f: search_regex(q)} for f in fields]
    repo = ctx.repo(model)
    items = await repo.find(query).sort("-created_at").skip((page - 1) * size).limit(size).to_list()
    return {"items": [out(i) for i in items], "total": await repo.count(query)}


def _crud(path: str, model, schema: type[BaseModel], fields: list[str], label: str):
    @router.get(f"/{path}")
    async def list_items(q: str = "", page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                         ctx: Ctx = Depends(current_ctx)):
        return await _page(ctx, model, q, fields, page, size)

    @router.post(f"/{path}", status_code=201)
    async def create(body: schema, ctx: Ctx = Depends(current_ctx)):
        ctx.require("business.write")
        try:
            item = await ctx.repo(model).add(**body.model_dump())
        except DuplicateKeyError:
            raise HTTPException(409, f"A {label} with this identifier already exists")
        await log_activity(ctx.org_id, ctx.user_id, f"{label}.created", item.name)
        return out(item)

    @router.put(f"/{path}/{{item_id}}")
    async def update(item_id: str, body: schema, ctx: Ctx = Depends(current_ctx)):
        ctx.require("business.write")
        repo = ctx.repo(model)
        item = await repo.get(item_id)
        try:
            return out(await repo.update(item, **body.model_dump()))
        except DuplicateKeyError:
            raise HTTPException(409, f"A {label} with this identifier already exists")

    @router.delete(f"/{path}/{{item_id}}")
    async def delete(item_id: str, ctx: Ctx = Depends(current_ctx)):
        ctx.require("business.write")
        await ctx.repo(model).delete(item_id)
        return {"ok": True}


_crud("products", Product, ProductIn, ["name", "sku", "category"], "product")
_crud("customers", Customer, CustomerIn, ["name", "email", "company"], "customer")


@router.get("/orders")
async def list_orders(q: str = "", status: str = "", page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                      ctx: Ctx = Depends(current_ctx)):
    return await _page(ctx, Order, q, ["number", "customer_name"], page, size, {"status": status} if status else None)


@router.post("/orders", status_code=201)
async def create_order(body: OrderIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require("business.write")
    customer = await ctx.repo(Customer).get(body.customer_id)
    items = []
    for line in body.items:
        product = await ctx.repo(Product).find_one({"sku": line.sku})
        if not product:
            raise HTTPException(400, f"Unknown SKU: {line.sku}")
        items.append({"sku": product.sku, "name": product.name, "price": product.price, "quantity": line.quantity})
    order = await ctx.repo(Order).add(
        number=f"ORD-{uuid.uuid4().hex[:8].upper()}", customer_id=str(customer.id), customer_name=customer.name,
        status=body.status, items=items, total=round(sum(i["price"] * i["quantity"] for i in items), 2),
        ordered_at=body.ordered_at or now())
    await log_activity(ctx.org_id, ctx.user_id, "order.created", order.number)
    return out(order)


@router.patch("/orders/{order_id}")
async def update_order(order_id: str, body: OrderStatusIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require("business.write")
    repo = ctx.repo(Order)
    return out(await repo.update(await repo.get(order_id), status=body.status))


@router.delete("/orders/{order_id}")
async def delete_order(order_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require("business.write")
    await ctx.repo(Order).delete(order_id)
    return {"ok": True}


@router.post("/demo/sample-data")
async def sample_data(ctx: Ctx = Depends(current_ctx)):
    """One clearly labelled sample order, so a visitor can try agents at once. Safe to call twice."""
    ctx.require("business.write")
    orders = ctx.repo(Order)
    if not await orders.find_one({"number": "DEMO-1001"}):
        customers = ctx.repo(Customer)
        email = "sample.customer@example.com"
        customer = await customers.find_one({"email": email}) or await customers.add(name="Sample Customer (demo)",
                                                                                   email=email)
        products = ctx.repo(Product)
        product = await products.find_one({"sku": "DEMO-CHAIR"}) or await products.add(
            sku="DEMO-CHAIR", name="Office Chair (demo)", price=120, stock=8)
        await orders.add(number="DEMO-1001", customer_id=str(customer.id), customer_name=customer.name,
                         items=[{"sku": product.sku, "name": product.name, "quantity": 2, "price": product.price}],
                         total=2 * product.price)
    return {"order": "DEMO-1001"}
