import re
from typing import Any

from beanie import Document


def out(doc: Document, *exclude: str) -> dict[str, Any]:
    data = doc.model_dump(mode="json", exclude={"revision_id", *exclude})
    data["id"] = str(doc.id)
    return data


def search_regex(text: str) -> dict[str, str]:
    return {"$regex": re.escape(text[:100]), "$options": "i"}


def sse(event: str, data: dict[str, Any]) -> str:
    import json

    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


SSE_HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}
