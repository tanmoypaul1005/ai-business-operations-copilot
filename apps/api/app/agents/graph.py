"""LangGraph tool-calling agent: agent -> (approval) -> tools -> agent, with limits and interrupts."""
import operator
import time
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, interrupt

from app.agents import tools as toolkit
from app.llm import registry
from app.llm.base import LLMError


class State(TypedDict):
    messages: Annotated[list[dict], operator.add]
    iterations: int
    approved: bool
    status: str
    events: Annotated[list[dict], operator.add]
    usage: Annotated[list[list[float]], operator.add]


def build(ctx: toolkit.ToolContext, available: dict[str, toolkit.Tool], *, provider: str, model: str,
          temperature: float, max_iterations: int, checkpointer, thread_id: str):
    async def agent(state: State) -> dict[str, Any]:
        started = time.perf_counter()
        result = await registry.complete(
            ctx.org, ctx.user_id, "agent", state["messages"], provider=provider, model=model,
            temperature=temperature, tools=[t.spec for t in available.values()] or None)
        cost = registry.estimate_cost(model, result.input_tokens, result.output_tokens)
        update: dict[str, Any] = {
            "messages": [result.message()], "iterations": state["iterations"] + 1,
            "usage": [[result.input_tokens, result.output_tokens, cost]],
            # thread and n locate the checkpoint taken just before this call, for forking
            "events": [{"type": "llm", "thread": thread_id, "n": state["iterations"] + 1, "model": model,
                        "input_tokens": result.input_tokens, "output_tokens": result.output_tokens, "cost": cost,
                        "latency_ms": int((time.perf_counter() - started) * 1000), "result": result.text[:4000],
                        "tool_calls": [{"name": c["name"], "args": c["args"]} for c in result.tool_calls]}],
        }
        if not result.tool_calls:
            update["status"] = "completed"
        return update

    def route(state: State) -> str:
        calls = state["messages"][-1].get("tool_calls")
        if not calls:
            return END
        if state["iterations"] >= max_iterations:
            return "limit"
        if any(c["name"] in available and available[c["name"]].requires_approval for c in calls):
            return "approval"
        return "tools"

    def approval(state: State) -> dict[str, Any]:
        calls = [c for c in state["messages"][-1]["tool_calls"]
                 if c["name"] in available and available[c["name"]].requires_approval]
        decision = interrupt({"calls": [{"name": c["name"], "args": c["args"]} for c in calls]})
        return {"approved": bool(decision.get("approved")),
                "events": [{"type": "approval", "approved": bool(decision.get("approved")),
                            "by": decision.get("by", "")}]}

    async def run_tools(state: State) -> dict[str, Any]:
        messages, events = [], []
        for call in state["messages"][-1]["tool_calls"]:
            tool = available.get(call["name"])
            started = time.perf_counter()
            if tool is None:
                ok, content = False, "Error: unknown or unavailable tool"
            elif tool.requires_approval and not state["approved"]:
                ok, content = False, "Error: the user rejected this action"
            else:
                ok, content = await toolkit.execute(tool, ctx, call["args"])
            messages.append({"role": "tool", "tool_call_id": call["id"], "name": call["name"],
                             "provider_call_id": call.get("provider_call_id"), "content": content})
            events.append({"type": "tool", "name": call["name"], "args": call["args"], "ok": ok,
                           "result": content[:1500], "latency_ms": int((time.perf_counter() - started) * 1000)})
        return {"messages": messages, "events": events, "approved": False}

    def limit(state: State) -> dict[str, Any]:
        return {"status": "max_iterations"}

    graph = StateGraph(State)
    graph.add_node("agent", agent, retry_policy=RetryPolicy(max_attempts=2, retry_on=LLMError))
    graph.add_node("approval", approval)
    graph.add_node("tools", run_tools)
    graph.add_node("limit", limit)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", route, ["approval", "tools", "limit", END])
    graph.add_edge("approval", "tools")
    graph.add_edge("tools", "agent")
    graph.add_edge("limit", END)
    return graph.compile(checkpointer=checkpointer)
