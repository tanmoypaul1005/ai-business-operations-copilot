import hashlib
import re
import uuid
from collections import Counter

from qdrant_client import AsyncQdrantClient, models

from app.core.config import get_settings
from app.rag import mongo_vectors

_client: AsyncQdrantClient | None = None


def client() -> AsyncQdrantClient:
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncQdrantClient(":memory:") if s.qdrant_url == ":memory:" else AsyncQdrantClient(
            url=s.qdrant_url, api_key=s.qdrant_api_key or None, timeout=30)
    return _client


async def close() -> None:
    global _client
    if _client:
        await _client.close()
        _client = None


def collection_name(provider: str, model: str) -> str:
    return re.sub(r"[^a-z0-9_]", "_", f"chunks_{provider}_{model}_{get_settings().embedding_dim}".lower())


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"\w+", text.lower()) if len(t) > 1]


def sparse(text: str, *, query: bool = False) -> models.SparseVector:
    """Hashed term frequencies; Qdrant applies IDF, giving BM25-style keyword scoring."""
    counts: Counter[int] = Counter(
        int.from_bytes(hashlib.blake2b(t.encode(), digest_size=4).digest(), "big") for t in tokens(text))
    values = [1.0 if query else (c * 2.2) / (c + 1.2) for c in counts.values()]
    return models.SparseVector(indices=list(counts.keys()), values=values)


async def ensure_collection(name: str) -> None:
    if await client().collection_exists(name):
        return
    await client().create_collection(
        name,
        vectors_config={"dense": models.VectorParams(size=get_settings().embedding_dim, distance=models.Distance.COSINE)},
        sparse_vectors_config={"keywords": models.SparseVectorParams(modifier=models.Modifier.IDF)},
    )
    if get_settings().qdrant_url != ":memory:":
        for field in ("organization_id", "knowledge_base_id", "document_id"):
            await client().create_payload_index(name, field, models.PayloadSchemaType.KEYWORD)


def tenant_filter(org_id: str, kb_ids: list[str] | None = None, document_id: str | None = None) -> models.Filter:
    if not org_id:
        raise ValueError("organization_id is required")
    must = [models.FieldCondition(key="organization_id", match=models.MatchValue(value=org_id))]
    if kb_ids is not None:
        must.append(models.FieldCondition(key="knowledge_base_id", match=models.MatchAny(any=kb_ids)))
    if document_id:
        must.append(models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id)))
    return models.Filter(must=must)


async def upsert(name: str, org_id: str, kb_id: str, document_id: str, filename: str,
                 chunks: list[dict], vectors: list[list[float]]) -> None:
    if not get_settings().qdrant_url:
        await mongo_vectors.upsert(name, [
            {"_id": f"{document_id}:{c['index']}", "organization_id": org_id, "knowledge_base_id": kb_id,
             "document_id": document_id, "filename": filename, "page": c["page"], "index": c["index"],
             "text": c["text"], "vector": v}
            for c, v in zip(chunks, vectors, strict=True)])
        return
    await ensure_collection(name)
    points = [
        models.PointStruct(
            id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{document_id}:{c['index']}")),
            vector={"dense": v, "keywords": sparse(c["text"])},
            payload={"organization_id": org_id, "knowledge_base_id": kb_id, "document_id": document_id,
                     "filename": filename, "page": c["page"], "index": c["index"], "text": c["text"]},
        )
        for c, v in zip(chunks, vectors, strict=True)
    ]
    for i in range(0, len(points), 100):
        await client().upsert(name, points[i:i + 100], wait=True)


async def delete_document(name: str, org_id: str, document_id: str) -> None:
    if not get_settings().qdrant_url:
        tenant_filter(org_id)  # rejects an empty organization
        await mongo_vectors.delete_document(name, org_id, document_id)
    elif await client().collection_exists(name):
        await client().delete(name, models.FilterSelector(filter=tenant_filter(org_id, document_id=document_id)))


async def search(name: str, org_id: str, kb_ids: list[str], vector: list[float], text: str,
                 limit: int, mode: str = "hybrid") -> list[dict]:
    if not kb_ids:
        return []
    flt = tenant_filter(org_id, kb_ids)
    if not get_settings().qdrant_url:
        return await mongo_vectors.search(name, org_id, kb_ids, vector, set(tokens(text)), tokens, limit, mode)
    if not await client().collection_exists(name):
        return []
    if mode == "semantic":
        res = await client().query_points(name, query=vector, using="dense", query_filter=flt, limit=limit)
    else:
        res = await client().query_points(
            name,
            prefetch=[
                models.Prefetch(query=vector, using="dense", filter=flt, limit=limit * 3),
                models.Prefetch(query=sparse(text, query=True), using="keywords", filter=flt, limit=limit * 3),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF), query_filter=flt, limit=limit)
    return [{**p.payload, "score": p.score} for p in res.points]
