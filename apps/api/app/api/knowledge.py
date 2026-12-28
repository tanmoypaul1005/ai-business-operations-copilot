import uuid

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile

from app.core.config import get_settings
from app.core.deps import Ctx, current_ctx, rate_limit
from app.llm.base import LLMError
from app.models import Evaluation, KnowledgeBase, KnowledgeDocument
from app.rag import extract, vector
from app.rag.retrieve import retrieve
from app.schemas import EvaluationIn, KnowledgeBaseIn, SearchIn
from app.services import storage
from app.services.orgs import log_activity
from app.tasks.worker import enqueue
from app.utils.common import out, search_regex

router = APIRouter(tags=["knowledge"])


@router.get("/knowledge-bases")
async def list_kbs(ctx: Ctx = Depends(current_ctx)):
    kbs = await ctx.repo(KnowledgeBase).find().sort("-created_at").to_list()
    counts = {r["_id"]: r["n"] for r in await ctx.repo(KnowledgeDocument).aggregate(
        [{"$group": {"_id": "$knowledge_base_id", "n": {"$sum": 1}}}])}
    return [{**out(k), "document_count": counts.get(str(k.id), 0)} for k in kbs]


@router.post("/knowledge-bases", status_code=201)
async def create_kb(body: KnowledgeBaseIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require("documents.write")
    model = getattr(get_settings(), f"{body.embedding_provider}_embedding_model")
    return out(await ctx.repo(KnowledgeBase).add(embedding_model=model, **body.model_dump()))


async def _remove_document(ctx: Ctx, kb: KnowledgeBase, doc: KnowledgeDocument) -> None:
    name = vector.collection_name(kb.embedding_provider, kb.embedding_model)
    await vector.delete_document(name, ctx.org_id, str(doc.id))
    await storage.delete(doc.storage_key)
    await doc.delete()


@router.delete("/knowledge-bases/{kb_id}")
async def delete_kb(kb_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require_admin()
    kb = await ctx.repo(KnowledgeBase).get(kb_id)
    for doc in await ctx.repo(KnowledgeDocument).find({"knowledge_base_id": kb_id}).to_list():
        await _remove_document(ctx, kb, doc)
    await kb.delete()
    return {"ok": True}


@router.get("/documents")
async def list_documents(knowledge_base_id: str = "", q: str = "", folder: str = "", ctx: Ctx = Depends(current_ctx)):
    query: dict = {}
    if knowledge_base_id:
        query["knowledge_base_id"] = knowledge_base_id
    if q:
        query["filename"] = search_regex(q)
    if folder:
        query["folder"] = folder
    docs = await ctx.repo(KnowledgeDocument).find(query).sort("-created_at").limit(500).to_list()
    return [out(d, "storage_key") for d in docs]


@router.post("/knowledge-bases/{kb_id}/documents", status_code=201)
async def upload(kb_id: str, files: list[UploadFile], folder: str = Form("", max_length=100),
                 ctx: Ctx = Depends(current_ctx)):
    ctx.require("documents.write")
    await ctx.repo(KnowledgeBase).get(kb_id)
    await rate_limit(f"upload:{ctx.user_id}", 30)
    if len(files) > 10:
        raise HTTPException(400, "Upload at most 10 files at a time")
    allowed = get_settings().guest_max_documents
    if ctx.user.is_guest and await ctx.repo(KnowledgeDocument).count({"uploaded_by": ctx.user_id}) + len(files) > allowed:
        raise HTTPException(403, f"Guests can keep {allowed} documents. Create a free account to add more.")
    created, rejected = [], []
    limit = get_settings().max_upload_mb * 1024 * 1024
    for file in files:
        name = (file.filename or "file").replace("\\", "/").split("/")[-1][:200]
        data = await file.read(limit + 1)
        try:
            ext = extract.validate(name, data)
        except ValueError as e:
            rejected.append({"filename": name, "error": str(e)})
            continue
        key = f"{ctx.org_id}/{uuid.uuid4().hex}{ext}"
        await storage.put(key, data)
        doc = await ctx.repo(KnowledgeDocument).add(
            knowledge_base_id=kb_id, filename=name, folder=folder.strip(), storage_key=key, size=len(data),
            mime=extract.EXTENSIONS[ext], uploaded_by=ctx.user_id)
        await enqueue("process_document", ctx.org_id, str(doc.id))
        await log_activity(ctx.org_id, ctx.user_id, "document.uploaded", name)
        created.append(out(doc, "storage_key"))
    return {"documents": created, "rejected": rejected}


@router.get("/documents/{document_id}")
async def get_document(document_id: str, ctx: Ctx = Depends(current_ctx)):
    return out(await ctx.repo(KnowledgeDocument).get(document_id), "storage_key")


@router.get("/documents/{document_id}/download")
async def download(document_id: str, ctx: Ctx = Depends(current_ctx)):
    doc = await ctx.repo(KnowledgeDocument).get(document_id)
    safe = "".join(c for c in doc.filename if c.isascii() and c.isprintable() and c not in '"\\') or "document"
    return Response(await storage.get(doc.storage_key), media_type=doc.mime,
                    headers={"Content-Disposition": f'attachment; filename="{safe}"'})


@router.post("/documents/{document_id}/retry")
async def retry(document_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require("documents.write")
    repo = ctx.repo(KnowledgeDocument)
    doc = await repo.get(document_id)
    if doc.status not in ("failed", "completed", "uploaded"):
        raise HTTPException(409, "Document is already processing")
    await repo.update(doc, status="uploaded", error="")
    await enqueue("process_document", ctx.org_id, document_id)
    return {"ok": True}


@router.delete("/documents/{document_id}")
async def delete_document(document_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require("documents.write")
    doc = await ctx.repo(KnowledgeDocument).get(document_id)
    await _remove_document(ctx, await ctx.repo(KnowledgeBase).get(doc.knowledge_base_id), doc)
    return {"ok": True}


@router.post("/rag/search")
async def search(body: SearchIn, ctx: Ctx = Depends(current_ctx)):
    await rate_limit(f"search:{ctx.user_id}", 60)
    try:
        return await retrieve(ctx.org, ctx.user_id, body.knowledge_base_ids, body.query,
                              limit=body.limit, mode=body.mode, llm_rerank=body.rerank)
    except LLMError as e:
        raise HTTPException(400, str(e))


@router.get("/evaluations")
async def evaluations(ctx: Ctx = Depends(current_ctx)):
    return [out(e) for e in await ctx.repo(Evaluation).find().sort("-created_at").limit(50).to_list()]


@router.post("/evaluations", status_code=201)
async def evaluate(body: EvaluationIn, ctx: Ctx = Depends(current_ctx)):
    ctx.require_account()
    ctx.require("documents.write")
    await ctx.repo(KnowledgeBase).get(body.knowledge_base_id)
    item = await ctx.repo(Evaluation).add(knowledge_base_id=body.knowledge_base_id, name=body.name,
                                          cases=[c.model_dump() for c in body.cases])
    await enqueue("run_evaluation", ctx.org_id, str(item.id), ctx.user_id)
    return out(item)


@router.delete("/evaluations/{evaluation_id}")
async def delete_evaluation(evaluation_id: str, ctx: Ctx = Depends(current_ctx)):
    ctx.require("documents.write")
    await ctx.repo(Evaluation).delete(evaluation_id)
    return {"ok": True}
