"""Read-only comparison of indexed texts with the current policy chunks."""
from adapters.factory import remote_rag, vector_store

LOOKUP_TIMEOUT_S = 5


def lookup(client, chunk_ids):
    from qdrant_client import models
    from core.knowledge.sparse_colbert.config import COLLECTION_NAME
    wanted = models.FieldCondition(key="chunk_id", match=models.MatchAny(any=chunk_ids))
    points, _ = client.scroll(
        COLLECTION_NAME, scroll_filter=models.Filter(must=[wanted]), limit=len(chunk_ids) * 2,
        with_payload=["chunk_id", "text"], with_vectors=False)
    return {p.payload["chunk_id"]: p.payload.get("text") or "" for p in points}


def indexed_texts(chunk_ids: list[str]) -> dict[str, str] | None:
    if not chunk_ids:
        return {}
    remote = remote_rag()
    try:
        if remote:
            return remote.indexed_texts(chunk_ids)
        return lookup(vector_store(timeout=LOOKUP_TIMEOUT_S).current()[0], chunk_ids)
    except Exception:
        return None
