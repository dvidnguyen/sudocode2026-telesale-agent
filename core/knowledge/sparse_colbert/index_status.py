"""What the policy search collection really holds for given chunks (read-only lookup, no model)."""
from __future__ import annotations

from qdrant_client import QdrantClient, models

from core.knowledge.sparse_colbert.config import COLLECTION_NAME, QDRANT_URL

LOOKUP_TIMEOUT_S = 5


def indexed_texts(chunk_ids: list[str]) -> dict[str, str] | None:
    """chunk_id -> indexed text, for the ids that are in the collection; None when it cannot be asked."""
    if not chunk_ids:
        return {}
    wanted = models.FieldCondition(key="chunk_id", match=models.MatchAny(any=chunk_ids))
    try:
        points, _ = QdrantClient(url=QDRANT_URL, timeout=LOOKUP_TIMEOUT_S).scroll(
            COLLECTION_NAME, scroll_filter=models.Filter(must=[wanted]), limit=len(chunk_ids) * 2,
            with_payload=["chunk_id", "text"], with_vectors=False)
    except Exception:
        return None
    return {p.payload["chunk_id"]: p.payload.get("text") or "" for p in points}
