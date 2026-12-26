"""Vector store kept in MongoDB, used when QDRANT_URL is empty.
Every matching chunk is scored in Python: fine for thousands of chunks, not for millions."""
import asyncio
import math
from collections import Counter

from app.core.db import get_db


def _collection(name: str):
    return get_db()[f"vectors_{name}"]


async def upsert(name: str, chunks: list[dict]) -> None:
    for i in range(0, len(chunks), 100):
        await _collection(name).insert_many(chunks[i:i + 100])


async def delete_document(name: str, org_id: str, document_id: str) -> None:
    await _collection(name).delete_many({"organization_id": org_id, "document_id": document_id})


def _cosine(a: list[float], b: list[float]) -> float:
    norm = math.hypot(*a) * math.hypot(*b)
    return math.sumprod(a, b) / norm if norm else 0.0


def _rank(rows: list[dict], vector: list[float], query: set[str], tokens, limit: int, mode: str) -> list[dict]:
    dense = [_cosine(vector, r["vector"]) for r in rows]
    by_dense = sorted(range(len(rows)), key=lambda i: -dense[i])
    if mode == "semantic":
        scores = {i: dense[i] for i in by_dense[:limit]}
    else:  # reciprocal rank fusion of vector and BM25-style keyword rankings
        counts = [Counter(tokens(r["text"])) for r in rows]
        idf = {t: math.log(1 + len(rows) / (1 + sum(t in c for c in counts))) for t in query}
        keyword = [sum(idf[t] * c[t] * 2.2 / (c[t] + 1.2) for t in query if t in c) for c in counts]
        by_keyword = sorted((i for i in range(len(rows)) if keyword[i]), key=lambda i: -keyword[i])
        scores = {}
        for ranking in (by_dense[:limit * 3], by_keyword[:limit * 3]):
            for position, i in enumerate(ranking):
                scores[i] = scores.get(i, 0.0) + 1 / (position + 2)
    best = sorted(scores, key=lambda i: -scores[i])[:limit]
    return [{**{k: v for k, v in rows[i].items() if k not in ("_id", "vector")}, "score": scores[i]} for i in best]


async def search(name: str, org_id: str, kb_ids: list[str], vector: list[float], query: set[str], tokens,
                 limit: int, mode: str) -> list[dict]:
    rows = await _collection(name).find(
        {"organization_id": org_id, "knowledge_base_id": {"$in": kb_ids}}).to_list()
    return await asyncio.to_thread(_rank, rows, vector, query, tokens, limit, mode)
