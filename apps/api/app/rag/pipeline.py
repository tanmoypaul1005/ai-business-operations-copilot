import asyncio
import logging

from beanie import PydanticObjectId

from app.llm import registry
from app.models import KnowledgeBase, KnowledgeDocument, Organization
from app.rag import chunking, extract, vector
from app.repositories.tenant import Repo
from app.services import storage

log = logging.getLogger(__name__)


async def process_document(org_id: str, document_id: str) -> None:
    repo = Repo(KnowledgeDocument, org_id)
    doc = await repo.get(document_id)

    async def status(value: str, **extra) -> None:
        await repo.update(doc, status=value, **extra)

    try:
        await status("processing", error="")
        org = await Organization.get(PydanticObjectId(org_id))
        kb = await Repo(KnowledgeBase, org_id).get(doc.knowledge_base_id)
        data = await storage.get(doc.storage_key)
        await status("extracting")
        pages = await asyncio.to_thread(extract.extract, doc.filename, data)
        if not pages:
            raise ValueError("No extractable text (scanned PDFs need OCR)")
        await status("chunking")
        chunks = chunking.chunk(pages, kb.chunk_size, kb.chunk_overlap, kb.chunk_strategy)
        if len(chunks) > 5000:
            raise ValueError("Document produces more than 5000 chunks; split it or raise the chunk size")
        await status("embedding")
        vectors = await registry.embed(org, doc.uploaded_by, kb.embedding_provider, kb.embedding_model,
                                       [c["text"] for c in chunks])
        name = vector.collection_name(kb.embedding_provider, kb.embedding_model)
        await vector.delete_document(name, org_id, document_id)
        await vector.upsert(name, org_id, doc.knowledge_base_id, document_id, doc.filename, chunks, vectors)
        await status("completed", chunk_count=len(chunks), page_count=max((p or 0 for p, _ in pages), default=0))
    except Exception as e:  # record any failure so the user can see it and retry
        log.exception("Processing failed for document %s", document_id)
        await status("failed", error=str(e)[:500])
