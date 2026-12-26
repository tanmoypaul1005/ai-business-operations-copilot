"""Compiles a saved workflow definition into a LangGraph graph (one node per step, forward edges only)."""
import operator
import re
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents import tools as toolkit
from app.llm import registry
from app.models import Agent
from app.repositories.tenant import Repo

STEP_TYPES = ["llm", "knowledge", "tool", "agent", "condition", "approval"]


def merge(a: dict, b: dict) -> dict:
    return {**a, **b}


class State(TypedDict):
    input: str
    outputs: Annotated[dict[str, str], merge]
    last: str
    passed: bool
    status: str
    events: Annotated[list[dict], operator.add]
    usage: Annotated[list[list[float]], operator.add]


def validate_steps(steps: list[dict]) -> None:
    ids = [s.get("id") for s in steps]
    if not steps or len(steps) > 30:
        raise ValueError("A workflow needs between 1 and 30 steps")
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and re.fullmatch(r"[a-z0-9_]{1,30}", i)
                                            and i not in ("input", "last", "outputs") for i in ids):
        raise ValueError("Step ids must be unique and use a-z, 0-9 or _")
    for index, step in enumerate(steps):
        if step.get("type") not in STEP_TYPES:
            raise ValueError(f"Unknown step type: {step.get('type')}")
        target = step.get("config", {}).get("on_false")
        if step["type"] == "condition" and target and target != "stop" and target not in ids[index + 1:]:
            raise ValueError("'on_false' must be 'stop' or a later step id")


def render(template: str, state: State) -> str:
    def replace(match: re.Match) -> str:
        key = match.group(1)
        if key == "input":
            return state["input"]
        if key == "last":
            return state["last"]
        return state["outputs"].get(key.removeprefix("steps."), "")

    return re.sub(r"\{\{\s*([\w.]+)\s*\}\}", replace, template or "")


def condition(left: str, op: str, right: str) -> bool:
    if op == "contains":
        return right.lower() in left.lower()
    if op == "equals":
        return left.strip().lower() == right.strip().lower()
    if op in ("gt", "lt"):
        try:
            a, b = float(left.strip()), float(right.strip())
        except ValueError:
            return False
        return a > b if op == "gt" else a < b
    return bool(left.strip())


def _node(step: dict, ctx: toolkit.ToolContext, available: dict[str, toolkit.Tool]):
    cfg = step.get("config", {})
    sid, kind = step["id"], step["type"]

    async def run(state: State) -> dict[str, Any]:
        usage: list[list[float]] = []
        ok, output, passed = True, "", True

        async def llm(system: str, prompt: str, provider="", model=""):
            provider, model = registry.resolve_model(ctx.org, provider, model)
            res = await registry.complete(ctx.org, ctx.user_id, "workflow", [
                {"role": "system", "content": system or "You are a step in a business workflow. Be concise."},
                {"role": "user", "content": prompt}], provider=provider, model=model, temperature=0.3)
            usage.append([res.input_tokens, res.output_tokens,
                          registry.estimate_cost(model, res.input_tokens, res.output_tokens)])
            return res.text

        if kind == "llm":
            output = await llm(cfg.get("system", ""), render(cfg.get("prompt", "{{last}}"), state),
                               cfg.get("provider", ""), cfg.get("model", ""))
        elif kind == "agent":  # a single reasoning turn using the agent's instructions and model
            agent = await Repo(Agent, ctx.org_id).get(cfg.get("agent_id", ""))
            output = await llm(agent.instructions, render(cfg.get("prompt", "{{last}}"), state),
                               agent.provider, agent.model)
        elif kind == "knowledge":
            tool_ctx = toolkit.ToolContext(ctx.org, ctx.user_id, cfg.get("knowledge_base_ids", []))
            ok, output = await toolkit.execute(toolkit.BUILTIN["search_knowledge"], tool_ctx,
                                               {"query": render(cfg.get("query", "{{input}}"), state)})
        elif kind == "tool":
            tool = available.get(sid)
            if tool is None:
                raise ValueError(f"Step '{sid}': tool is unavailable")
            args = {k: render(v, state) if isinstance(v, str) else v for k, v in cfg.get("arguments", {}).items()}
            if tool.requires_approval:
                decision = interrupt({"step": sid, "calls": [{"name": tool.spec.name, "args": args}]})
                if not decision.get("approved"):
                    return {"status": "cancelled", "passed": False,
                            "events": [{"type": "approval", "name": sid, "approved": False}]}
            ok, output = await toolkit.execute(tool, ctx, args)
        elif kind == "condition":
            passed = condition(render(cfg.get("left", "{{last}}"), state), cfg.get("operator", "not_empty"),
                               render(cfg.get("right", ""), state))
            output = state["last"]
        elif kind == "approval":
            decision = interrupt({"step": sid, "message": render(cfg.get("message", "Approve to continue"), state)})
            passed = bool(decision.get("approved"))
            output = state["last"]
        event = {"type": kind, "name": step.get("name") or sid, "ok": ok, "result": output[:1500]}
        if kind in ("condition", "approval"):
            event["passed"] = passed
        update = {"outputs": {sid: output}, "last": output, "passed": passed, "events": [event], "usage": usage}
        if not ok:
            update["status"] = "failed"
        if kind == "approval" and not passed:
            update["status"] = "cancelled"
        return update

    return run


async def build(steps: list[dict], ctx: toolkit.ToolContext, checkpointer):
    validate_steps(steps)
    available: dict[str, toolkit.Tool] = {}
    for step in steps:
        if step["type"] == "tool":
            found = await toolkit.resolve(ctx.org_id, [step.get("config", {}).get("tool", "")])
            if found:
                available[step["id"]] = next(iter(found.values()))
    graph = StateGraph(State)
    for step in steps:
        graph.add_node(step["id"], _node(step, ctx, available))
    graph.add_edge(START, steps[0]["id"])
    for index, step in enumerate(steps):
        nxt = steps[index + 1]["id"] if index + 1 < len(steps) else END
        kind = step["type"]
        false_target = step.get("config", {}).get("on_false") or "stop"
        false_target = END if false_target == "stop" or kind != "condition" else false_target

        def route(state: State, nxt=nxt, kind=kind, false_target=false_target):
            if state.get("status") in ("failed", "cancelled"):
                return END
            if kind == "condition" and not state["passed"]:
                return false_target
            return nxt

        graph.add_conditional_edges(step["id"], route, list({nxt, false_target, END}))
    return graph.compile(checkpointer=checkpointer)


