"""Read-only Lambda and HTTP query operations, one warm model per worker."""

from threading import RLock

from adapters.rag.inprocess import build
from core.knowledge.sparse_colbert.index_status import lookup

lock = RLock()
_backend = None


def backend(**options):
    global _backend
    if _backend is None:
        _backend = build("sparse_colbert", **options)
    return _backend


def handler(event, context=None):
    with lock:
        engine = backend()
        if event.get("operation") == "status":
            engine.refresh()
            return {"texts": lookup(engine.client, event["ids"])}
        if event.get("operation") != "query":
            raise ValueError("Unsupported operation")
        return {"rows": engine.retrieve(event["query"], event.get("top_k"))}
