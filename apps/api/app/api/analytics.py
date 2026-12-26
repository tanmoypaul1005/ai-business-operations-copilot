from datetime import date, datetime, time, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query

from app.agents.tools import metrics
from app.core.deps import Ctx, current_ctx
from app.models import (Activity, Agent, Conversation, Execution, KnowledgeDocument, McpExecution, Usage)
from app.utils.common import out

router = APIRouter(tags=["analytics"])


def date_range(start: date | None = None, end: date | None = None, tz: int = Query(0, ge=-840, le=840)):
    """tz = minutes east of UTC, so that 'today' matches the user's calendar day."""
    offset = timezone(timedelta(minutes=tz))
    end = end or datetime.now(offset).date()
    start = start or end - timedelta(days=29)
    if start > end or (end - start).days > 366:
        raise HTTPException(400, "Invalid date range (maximum 366 days)")
    return (datetime.combine(start, time.min, offset), datetime.combine(end + timedelta(days=1), time.min, offset),
            f"{'+' if tz >= 0 else '-'}{abs(tz) // 60:02d}:{abs(tz) % 60:02d}")


@router.get("/dashboard")
async def dashboard(period=Depends(date_range), ctx: Ctx = Depends(current_ctx)):
    since, until, tz = period
    in_range = {"created_at": {"$gte": since, "$lt": until}}
    match = {"$match": in_range}
    totals = {"$group": {"_id": None, "input": {"$sum": "$input_tokens"}, "output": {"$sum": "$output_tokens"},
                         "cost": {"$sum": "$cost"}}}
    usage = ctx.repo(Usage)
    total = await usage.aggregate([match, totals])
    trend = await usage.aggregate([match, {"$group": {
        "_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": tz}},
        "tokens": {"$sum": {"$add": ["$input_tokens", "$output_tokens"]}}, "cost": {"$sum": "$cost"},
        "requests": {"$sum": 1}}}, {"$sort": {"_id": 1}}])
    by_model = await usage.aggregate([match, {"$group": {
        "_id": "$model", "tokens": {"$sum": {"$add": ["$input_tokens", "$output_tokens"]}},
        "cost": {"$sum": "$cost"}}}, {"$sort": {"tokens": -1}}])
    agents = await ctx.repo(Execution).aggregate([match, {"$match": {"kind": "agent"}}, {"$group": {
        "_id": "$target_name", "runs": {"$sum": 1},
        "completed": {"$sum": {"$cond": [{"$eq": ["$status", "completed"]}, 1, 0]}},
        "avg_ms": {"$avg": "$duration_ms"}, "cost": {"$sum": "$cost"}}}, {"$sort": {"runs": -1}}, {"$limit": 10}])
    documents = await ctx.repo(KnowledgeDocument).aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}])
    # conversation titles and personal activity are private to their author
    conversations = await ctx.repo(Conversation).find({"user_id": ctx.user_id}).sort("-updated_at").limit(5).to_list()
    mine = {} if ctx.role != "MEMBER" else {"user_id": ctx.user_id}
    activity = await ctx.repo(Activity).find(mine).sort("-created_at").limit(10).to_list()
    t = total[0] if total else {"input": 0, "output": 0, "cost": 0}
    return {
        "totals": {
            "conversations": await ctx.repo(Conversation).count(in_range),
            "documents": await ctx.repo(KnowledgeDocument).count(in_range),
            "active_agents": await ctx.repo(Agent).count({"enabled": True}),
            "mcp_executions": await ctx.repo(McpExecution).count(in_range),
            "input_tokens": t["input"], "output_tokens": t["output"], "cost": round(t["cost"], 6),
        },
        "usage_trend": [{"date": r["_id"], "tokens": r["tokens"], "cost": round(r["cost"], 6),
                         "requests": r["requests"]} for r in trend],
        "by_model": [{"model": r["_id"], "tokens": r["tokens"], "cost": round(r["cost"], 6)} for r in by_model],
        "agent_performance": [{"name": r["_id"], "runs": r["runs"], "success_rate": round(r["completed"] / r["runs"], 3),
                               "avg_ms": int(r["avg_ms"] or 0), "cost": round(r["cost"], 6)} for r in agents],
        "document_status": {r["_id"]: r["n"] for r in documents},
        "recent_conversations": [{"id": str(c.id), "title": c.title, "updated_at": c.updated_at} for c in conversations],
        "recent_activity": [out(a) for a in activity],
    }


@router.get("/analytics/business")
async def business(days: int = Query(30, ge=1, le=365), ctx: Ctx = Depends(current_ctx)):
    return await metrics(ctx.org_id, days)
