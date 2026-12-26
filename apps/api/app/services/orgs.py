from app.models import Activity, Agent, Membership, Organization, Role

BUILTIN_AGENTS = [
    {"name": "Customer Support Agent", "description": "Answers customers using products, orders and policies.",
     "instructions": "Answer customer questions politely and concisely. Check orders and products with tools and "
                     "search company policies before stating them.",
     "tools": ["search_products", "check_availability", "get_order", "search_orders", "search_knowledge"]},
    {"name": "Business Analyst Agent", "description": "Calculates metrics, finds trends and writes reports.",
     "instructions": "Analyse business data. Always fetch metrics with tools, show the numbers, then state trends "
                     "and a short summary. Use the calculator for arithmetic.",
     "tools": ["business_metrics", "search_orders", "search_products", "calculator"]},
    {"name": "Order Management Agent", "description": "Finds orders, checks stock and updates order status.",
     "instructions": "Help staff manage orders. Status changes require human approval.",
     "tools": ["search_orders", "get_order", "check_availability", "search_customers", "update_order_status"]},
]


async def create_organization(name: str, user_id: str) -> Organization:
    org = await Organization(name=name).insert()
    await Membership(organization_id=str(org.id), user_id=user_id, role=Role.ORGANIZATION_OWNER).insert()
    for spec in BUILTIN_AGENTS:
        await Agent(organization_id=str(org.id), builtin=True, **spec).insert()
    return org


async def log_activity(org_id: str, user_id: str, action: str, detail: str = "") -> None:
    await Activity(organization_id=org_id, user_id=user_id, action=action, detail=detail[:200]).insert()
