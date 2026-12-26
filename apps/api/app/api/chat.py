import asyncio

from beanie import PydanticObjectId
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from app.core.deps import Ctx, current_ctx, rate_limit
from app.llm import registry
from app.llm.base import LLMError
from app.models import Attachment, Conversation, KnowledgeBase, Message
from app.rag import extract
from app.schemas import ChatIn, ConversationIn, FeedbackIn
from app.services import chat
from app.utils.common import SSE_HEADERS, out, search_regex, sse

router = APIRouter(tags=["chat"])


async def _own(ctx: Ctx, conversation_id: str) -> Conversation:
    conv = await ctx.repo(Conversation).get(conversation_id)
    if conv.user_id != ctx.user_id:  # conversations are private to their author
        raise HTTPException(404, "Conversation not found")
    return conv


@router.get("/conversations")
async def list_conversations(q: str = "", archived: bool = False, ctx: Ctx = Depends(current_ctx)):
    query: dict = {"user_id": ctx.user_id, "archived": archived}
    if q:
        matches = await ctx.repo(Message).find({"content": search_regex(q)}).limit(200).to_list()
        query["$or"] = [{"title": search_regex(q)},
                        {"_id": {"$in": [PydanticObjectId(m.conversation_id) for m in matches]}}]
    items = await ctx.repo(Conversation).find(query).sort("-updated_at").limit(100).to_list()
    return [out(c, "summary") for c in items]


async def _check_kbs(ctx: Ctx, data: dict) -> None:
    for kb_id in data.get("knowledge_base_ids") or []:
        await ctx.repo(KnowledgeBase).get(kb_id)


@router.post("/conversations", status_code=201)
async def create_conversation(body: ConversationIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require("chat")
    data = body.model_dump(exclude_none=True)
    await _check_kbs(ctx, data)
    return out(await ctx.repo(Conversation).add(user_id=ctx.user_id, **data))


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, ctx: Ctx = Depends(current_ctx)):
    conv = await _own(ctx, conversation_id)
    messages = await ctx.repo(Message).find({"conversation_id": conversation_id}).sort("+created_at").to_list()
    ids = [PydanticObjectId(i) for m in messages for i in m.attachment_ids]
    files = {str(a.id): a.filename for a in await ctx.repo(Attachment).find({"_id": {"$in": ids}}).to_list()}
    return {**out(conv), "messages": [
        {**out(m), "attachments": [{"id": i, "filename": files.get(i, "file")} for i in m.attachment_ids]}
        for m in messages]}


@router.patch("/conversations/{conversation_id}")
async def update_conversation(conversation_id: str, body: ConversationIn, ctx: Ctx = Depends(current_ctx)):
    conv = await _own(ctx, conversation_id)
    data = body.model_dump(exclude_none=True)
    await _check_kbs(ctx, data)
    return out(await ctx.repo(Conversation).update(conv, **data))


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, ctx: Ctx = Depends(current_ctx)):
    conv = await _own(ctx, conversation_id)
    await ctx.repo(Message).find({"conversation_id": conversation_id}).delete()
    await conv.delete()
    return {"ok": True}


@router.post("/attachments", status_code=201)
async def attach(file: UploadFile, ctx: Ctx = Depends(current_ctx)):
    ctx.require("chat")
    data = await file.read()
    name = (file.filename or "file")[:200]
    try:
        extract.validate(name, data)
        pages = await asyncio.to_thread(extract.extract, name, data)
    except Exception as e:
        raise HTTPException(400, str(e)[:200])
    item = await ctx.repo(Attachment).add(user_id=ctx.user_id, filename=name, size=len(data),
                                          text="\n\n".join(t for _, t in pages)[:50000])
    return {"id": str(item.id), "filename": item.filename}


@router.post("/conversations/{conversation_id}/stream")
async def stream(conversation_id: str, body: ChatIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require("chat")
    await rate_limit(f"chat:{ctx.user_id}", 30)
    conv = await _own(ctx, conversation_id)
    provider, _ = registry.resolve_model(ctx.org, conv.provider, conv.model)
    try:
        registry.get_provider(ctx.org, provider)
    except LLMError as e:
        raise HTTPException(400, str(e))
    repo = ctx.repo(Message)
    content = body.content.strip()

    if body.regenerate:
        last = await repo.find({"conversation_id": conversation_id, "role": "user"}).sort("-created_at").first_or_none()
        if not last:
            raise HTTPException(400, "Nothing to regenerate")
        await repo.find({"conversation_id": conversation_id, "created_at": {"$gt": last.created_at}}).delete()
        content = last.content
    else:
        if not content:
            raise HTTPException(400, "Message is empty")
        for attachment_id in body.attachment_ids:
            item = await ctx.repo(Attachment).get(attachment_id)
            if item.user_id != ctx.user_id:
                raise HTTPException(404, "Attachment not found")
        if body.edit_message_id:  # editing replaces that message and everything after it
            target = await repo.get(body.edit_message_id)
            if target.conversation_id != conversation_id or target.role != "user":
                raise HTTPException(400, "Only your own messages can be edited")
            await repo.find({"conversation_id": conversation_id, "created_at": {"$gte": target.created_at}}).delete()
        await repo.add(conversation_id=conversation_id, role="user", content=content,
                       attachment_ids=body.attachment_ids)
        if conv.title == "New conversation":
            conv.title = content.splitlines()[0][:60]
    total = await repo.count({"conversation_id": conversation_id})
    if conv.summarized_count >= total:
        conv.summary, conv.summarized_count = "", 0
    await conv.save()

    async def events():
        async for event, data in chat.generate(ctx, conv, content):
            yield sse(event, data)

    return StreamingResponse(events(), media_type="text/event-stream", headers=SSE_HEADERS)


@router.post("/messages/{message_id}/feedback")
async def feedback(message_id: str, body: FeedbackIn, ctx: Ctx = Depends(current_ctx)):
    repo = ctx.repo(Message)
    message = await repo.get(message_id)
    await _own(ctx, message.conversation_id)
    await repo.update(message, feedback=body.feedback)
    return {"ok": True}
