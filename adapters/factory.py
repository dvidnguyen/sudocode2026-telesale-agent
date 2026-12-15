"""Provider composition root. Avoid importing model libraries in callers."""

import os

from config.providers import provider, required
from core.storage.contracts import ObjectStore


def storage(name: str) -> ObjectStore:
    if provider(f"{name}_STORAGE_PROVIDER") == "s3":
        from adapters.storage.s3 import S3

        return S3(required(f"{name}_S3_BUCKET"), os.getenv(f"{name}_S3_PREFIX", name.lower()))
    from adapters.storage.filesystem import Filesystem

    defaults = {"INDEX": "data/knowledge/indexes", "DOCUMENT": "knowledge"}
    if name == "RECORDING":
        from core.voice.stream.recorder import record_dir

        defaults[name] = str(record_dir())
    return Filesystem(os.getenv(f"{name}_STORAGE_PATH", defaults[name]))


def vector_store(client=None, **kwargs):
    if client is None and provider("VECTOR_STORE_PROVIDER") == "qdrant_local":
        from adapters.vector.qdrant_local import LocalIndex

        return LocalIndex(storage("INDEX"))
    from adapters.vector.qdrant_server import ServerIndex

    return ServerIndex(client, **kwargs)


def remote_rag():
    transport = provider("RAG_TRANSPORT")
    if transport == "http":
        from adapters.rag.http import HTTP

        return HTTP(required("RAG_SERVICE_URL"))
    if transport == "lambda":
        from adapters.rag.lambda_rag import LambdaRAG

        return LambdaRAG()
    return None


def rag(name):
    from adapters.rag.inprocess import build

    return remote_rag() or build(name)
