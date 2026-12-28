"""Spending limits, checked before every model call. Calls already running can overshoot slightly."""
from datetime import datetime, timedelta

from beanie import PydanticObjectId

from app.core.config import get_settings
from app.core.security import now
from app.llm.base import LLMError
from app.models import Organization, Usage, User


async def _spent(query: dict, since: datetime) -> tuple[int, float]:
    rows = await Usage.find({**query, "created_at": {"$gte": since}}).aggregate([{"$group": {
        "_id": None, "tokens": {"$sum": {"$add": ["$input_tokens", "$output_tokens"]}},
        "cost": {"$sum": "$cost"}}}]).to_list()
    return (rows[0]["tokens"], rows[0]["cost"]) if rows else (0, 0.0)


async def month_usage(org_id: str) -> tuple[int, float]:
    """Tokens and estimated cost of this calendar month (UTC)."""
    return await _spent({"organization_id": org_id}, now().replace(day=1, hour=0, minute=0, second=0, microsecond=0))


async def check_budget(org: Organization, user_id: str) -> None:
    limit = get_settings().guest_daily_tokens
    if limit and PydanticObjectId.is_valid(user_id):
        user = await User.get(PydanticObjectId(user_id))
        # counted per user, so creating more organizations does not reset a guest's allowance
        if user and user.is_guest and (await _spent({"user_id": user_id}, now() - timedelta(days=1)))[0] >= limit:
            raise LLMError("Guest limit reached for today. Create an account to continue.")
    if org.monthly_token_quota or org.monthly_budget_usd:
        tokens, cost = await month_usage(str(org.id))
        if org.monthly_token_quota and tokens >= org.monthly_token_quota:
            raise LLMError("The organization's monthly token quota is used up.")
        if org.monthly_budget_usd and cost >= org.monthly_budget_usd:
            raise LLMError("The organization's monthly AI budget is used up.")
