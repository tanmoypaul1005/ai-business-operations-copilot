import time
from collections.abc import AsyncIterator

import anyio
from beanie import PydanticObjectId

from app.core.deps import Ctx
from app.core.security import now
from app.llm import registry
from app.llm.base import LLMError
from app.models import Attachment, Conversation, Message
from app.rag.retrieve import build_context, finalize_citations, retrieve

CONTEXT_CHARS = 60_000  # ~15k tokens of verbatim history before older turns are summarized
KEEP_RECENT = 8


async def _history(ctx: Ctx, conv: Conversation) -> list[dict]:
    messages = await ctx.repo(Message).find({"conversation_id": str(conv.id)}).sort("+created_at").to_list()
    messages = [m for m in messages if m.content and m.status != "error"]
    pending = messages[conv.summarized_count:]
    if sum(len(m.content) for m in pending) > CONTEXT_CHARS and len(pending) > KEEP_RECENT:
        old = pending[:-KEEP_RECENT]
        transcript = "\n".join(f"{m.role}: {m.content[:4000]}" for m in old)
        result = await registry.complete(ctx.org, ctx.user_id, "summary", [
            {"role": "system", "content": "Summarize this conversation, keeping facts, decisions and open "
                                          "questions. Merge it with the previous summary."},
            {"role": "user", "content": f"Previous summary:\n{conv.summary}\n\nNew turns:\n{transcript}"}],
            provider=conv.provider, model=conv.model, temperature=0.2, max_tokens=1500)
        await ctx.repo(Conversation).update(conv, summary=result.text,
                                            summarized_count=conv.summarized_count + len(old))
        pending = pending[-KEEP_RECENT:]

    attachment_ids = [PydanticObjectId(i) for m in pending for i in m.attachment_ids]
    files = {str(a.id): a for a in await ctx.repo(Attachment).find({"_id": {"$in": attachment_ids}}).to_list()}
    history = []
    for m in pending:
        content = m.content
        for i in m.attachment_ids:
            if i in files:
                content += f"\n\n<attached_file name=\"{files[i].filename}\">\n{files[i].text[:20000]}\n</attached_file>"
        history.append({"role": m.role, "content": content})
    return history


async def generate(ctx: Ctx, conv: Conversation, query: str) -> AsyncIterator[tuple[str, dict]]:
    """Streams the assistant reply for the current history and always persists what was produced."""
    provider, model = registry.resolve_model(ctx.org, conv.provider, conv.model)
    reply = await ctx.repo(Message).add(conversation_id=str(conv.id), role="assistant", provider=provider,
                                        model=model, status="cancelled")
    yield "start", {"message_id": str(reply.id), "provider": provider, "model": model}
    started = time.perf_counter()
    hits: list[dict] = []
    text, result = "", None
    try:
        system = [conv.system_prompt or "You are a helpful business operations assistant. Use Markdown."]
        if conv.knowledge_base_ids:
            yield "tool", {"name": "search_knowledge", "status": "running"}
            hits = await retrieve(ctx.org, ctx.user_id, conv.knowledge_base_ids, query)
            yield "tool", {"name": "search_knowledge", "status": "done", "results": len(hits)}
            system.append(build_context(hits))
        history = await _history(ctx, conv)
        if conv.summary:
            system.append(f"Summary of earlier conversation:\n{conv.summary}")
        messages = [{"role": "system", "content": "\n\n".join(system)}, *history]
        await registry.check_budget(ctx.org, ctx.user_id)
        async for kind, data in registry.get_provider(ctx.org, provider).stream(
                messages, model, temperature=conv.temperature, max_tokens=conv.max_tokens):
            if kind == "text":
                text += data
                yield "chunk", {"text": data}
            else:
                result = data
        reply.status = "completed"
    except LLMError as e:
        reply.status, reply.error = "error", str(e)
        yield "error", {"message": str(e)}
    finally:
        # runs on completion, errors and client disconnect (cancellation)
        with anyio.CancelScope(shield=True):
            reply.content, reply.citations = finalize_citations(text, hits)
            reply.response_ms = int((time.perf_counter() - started) * 1000)
            if result:
                reply.input_tokens, reply.output_tokens = result.input_tokens, result.output_tokens
            elif text:  # cancelled: providers report no usage, so estimate
                reply.output_tokens = len(text) // 4
            if reply.input_tokens or reply.output_tokens:
                await registry.record_usage(ctx.org_id, ctx.user_id, provider, model, "chat",
                                            reply.input_tokens, reply.output_tokens)
            await reply.save()
            await ctx.repo(Conversation).update(conv, updated_at=now())
    yield "done", {"id": str(reply.id), "content": reply.content, "citations": reply.citations,
                   "status": reply.status, "input_tokens": reply.input_tokens,
                   "output_tokens": reply.output_tokens, "response_ms": reply.response_ms}
