from contextlib import asynccontextmanager

import asyncio
from fastapi import FastAPI

from adapters.factory import vector_store
from core.knowledge.sparse_colbert.config import COLLECTION_NAME
from infra.rag.handler import backend, handler, lock


def initialize():
    from core.knowledge.sparse_colbert.impl.indexer import reindex_chunks
    from config.providers import provider

    store = vector_store()
    if provider("VECTOR_STORE_PROVIDER") == "qdrant_local":
        missing = store.revision() is None
    else:
        missing = not store.current()[0].collection_exists(COLLECTION_NAME)
    model = None
    if missing:
        from core.knowledge.sparse_colbert.impl.encoders import load_bge_model

        model = load_bge_model()
        reindex_chunks(store=store, bge_model=model, write_report=False)
    with lock:
        backend(store=store, bge_model=model).retrieve("warm up", 1)


@asynccontextmanager
async def lifespan(app):
    await asyncio.to_thread(initialize)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/query")
def query(body: dict):
    return handler(dict(body, operation="query"))


@app.post("/status")
def status(body: dict):
    return handler(dict(body, operation="status"))


@app.post("/reindex")
def reindex(body: dict):
    with lock:
        return backend().reindex(body["chunks"])
