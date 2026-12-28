"""Agents, workflows and their executions."""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.agents import runner, tools as toolkit
from app.agents.workflow_graph import validate_steps
from app.core.deps import Ctx, current_ctx, rate_limit
from app.models import Agent, Execution, KnowledgeBase, McpConnection, Workflow
from app.schemas import AgentIn, ApprovalIn, ForkIn, RunIn, WorkflowIn
from app.services.orgs import log_activity
from app.utils.common import SSE_HEADERS, out, sse

router = APIRouter(tags=["agents"])


@router.get("/tools")
async def list_tools(ctx: Ctx = Depends(current_ctx)):
    items = [{"name": n, "label": n.replace("_", " "), "description": t.spec.description,
              "parameters": t.spec.parameters, "requires_approval": t.requires_approval, "source": "Built-in"}
             for n, t in toolkit.BUILTIN.items()]
    for conn in await ctx.repo(McpConnection).find({"enabled": True}).to_list():
        items += [{"name": f"mcp:{conn.id}:{t['name']}", "label": t["name"], "description": t["description"],
                   "parameters": t.get("input_schema"), "requires_approval": conn.requires_approval,
                   "source": conn.name} for t in conn.tools]
    return items


@router.get("/agents")
async def list_agents(ctx: Ctx = Depends(current_ctx)):
    return [out(a) for a in await ctx.repo(Agent).find().sort("+created_at").to_list()]


async def _check_agent(ctx: Ctx, body: AgentIn) -> None:
    for kb_id in body.knowledge_base_ids:
        await ctx.repo(KnowledgeBase).get(kb_id)
    if len(await toolkit.resolve(ctx.org_id, body.tools)) != len(set(body.tools)):
        raise HTTPException(400, "One or more tools are unavailable")


@router.post("/agents", status_code=201)
async def create_agent(body: AgentIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("agents.manage")
    await _check_agent(ctx, body)
    return out(await ctx.repo(Agent).add(**body.model_dump()))


@router.put("/agents/{agent_id}")
async def update_agent(agent_id: str, body: AgentIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("agents.manage")
    repo = ctx.repo(Agent)
    agent = await repo.get(agent_id)
    await _check_agent(ctx, body)
    return out(await repo.update(agent, **body.model_dump()))


@router.delete("/agents/{agent_id}")
async def delete_agent(agent_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("agents.manage")
    await ctx.repo(Agent).delete(agent_id)
    return {"ok": True}


def _stream(ctx: Ctx, execution: Execution, resume: dict | None = None) -> StreamingResponse:
    async def events():
        async for event, data in runner.run(ctx.org, execution, resume):
            yield sse(event, data)

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)


async def _start(ctx: Ctx, kind: str, target, text: str) -> StreamingResponse:
    ctx.require("agents.run")
    await rate_limit(f"run:{ctx.user_id}", 20)
    if not target.enabled:
        raise HTTPException(400, "This item is disabled")
    execution = await ctx.repo(Execution).add(kind=kind, target_id=str(target.id), target_name=target.name,
                                              user_id=ctx.user_id, input=text)
    await log_activity(ctx.org_id, ctx.user_id, f"{kind}.run", target.name)
    return _stream(ctx, execution)


@router.post("/agents/{agent_id}/run")
async def run_agent(agent_id: str, body: RunIn, ctx: Ctx = Depends(current_ctx)):
    return await _start(ctx, "agent", await ctx.repo(Agent).get(agent_id), body.input)


@router.get("/workflows")
async def list_workflows(ctx: Ctx = Depends(current_ctx)):
    return [out(w) for w in await ctx.repo(Workflow).find().sort("-created_at").to_list()]


def _validated(body: WorkflowIn) -> dict:
    try:
        validate_steps(body.steps)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return body.model_dump()


@router.post("/workflows", status_code=201)
async def create_workflow(body: WorkflowIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("workflows.manage")
    return out(await ctx.repo(Workflow).add(**_validated(body)))


@router.put("/workflows/{workflow_id}")
async def update_workflow(workflow_id: str, body: WorkflowIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("workflows.manage")
    repo = ctx.repo(Workflow)
    return out(await repo.update(await repo.get(workflow_id), **_validated(body)))


@router.delete("/workflows/{workflow_id}")
async def delete_workflow(workflow_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("workflows.manage")
    await ctx.repo(Workflow).delete(workflow_id)
    return {"ok": True}


@router.post("/workflows/{workflow_id}/run")
async def run_workflow(workflow_id: str, body: RunIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    return await _start(ctx, "workflow", await ctx.repo(Workflow).get(workflow_id), body.input)


@router.get("/executions")
async def executions(kind: str = "", target_id: str = "", ctx: Ctx = Depends(current_ctx)):
    query: dict = {}
    if ctx.role == "MEMBER":
        query["user_id"] = ctx.user_id
    if kind:
        query["kind"] = kind
    if target_id:
        query["target_id"] = target_id
    return [out(e) for e in await ctx.repo(Execution).find(query).sort("-created_at").limit(100).to_list()]


@router.post("/executions/{execution_id}/fork")
async def fork(execution_id: str, body: ForkIn, ctx: Ctx = Depends(current_ctx)):
    """Re-runs an agent from one of its LLM calls, optionally with different instructions or model."""
    ctx.require("agents.run")
    await rate_limit(f"run:{ctx.user_id}", 20)
    source = await ctx.repo(Execution).get(execution_id)
    if ctx.role == "MEMBER" and source.user_id != ctx.user_id:
        raise HTTPException(404, "Execution not found")
    step = source.steps[body.step] if body.step < len(source.steps) else {}
    if source.kind != "agent" or step.get("type") != "llm":
        raise HTTPException(400, "You can only fork from an LLM call of an agent run")
    changed = {k: v for k, v in body.model_dump(exclude={"step"}).items() if v or (k == "instructions" and v == "")}
    earlier = [{**s, "inherited": True} for s in source.steps[:body.step] if s.get("type") != "fork"]
    execution = await ctx.repo(Execution).add(
        kind="agent", target_id=source.target_id, target_name=source.target_name, user_id=ctx.user_id,
        input=source.input, parent_id=str(source.id), fork_step=step["n"], overrides=changed,
        steps=[*earlier, {"type": "fork", "thread": step["thread"], "n": step["n"]}])
    await log_activity(ctx.org_id, ctx.user_id, "execution.forked", source.target_name)
    return _stream(ctx, execution)


@router.post("/executions/{execution_id}/approval")
async def approve(execution_id: str, body: ApprovalIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    execution = await ctx.repo(Execution).get(execution_id)
    # atomic claim so an approval cannot be applied twice
    claimed = await Execution.get_pymongo_collection().update_one(
        {"_id": execution.id, "organization_id": ctx.org_id, "status": "waiting_approval"},
        {"$set": {"status": "running"}})
    if not claimed.modified_count:
        raise HTTPException(409, "This execution is not waiting for approval")
    execution.status = "running"
    await log_activity(ctx.org_id, ctx.user_id, "execution.approved" if body.approved else "execution.rejected",
                       execution.target_name)
    return _stream(ctx, execution, {"approved": body.approved, "by": ctx.user.name})
