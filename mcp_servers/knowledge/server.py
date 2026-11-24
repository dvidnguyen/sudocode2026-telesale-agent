"""`mcp-knowledge`: policy / FAQ retrieval (RAG) as an MCP server, read-only (đề C.3 M2).

Tools (both read-only): `knowledge__search(query, variant?)`: the same `QdrantRetriever` the agent ran in-process (BGE-M3 +
Qdrant, internal chunks never, superseded versions only when the query asks for an old policy), so moving RAG
behind MCP changes the transport, not the documents. Masking of restricted numbers (`docs_block`) stays in the
agent. The model loads once per server process; the default variant (`HARNESS_RAG`) is warmed before serving.
`knowledge__candidates` returns the raw top matches before those rules, for the
Tri thức page's "why was this chunk dropped". A search failure returns `{"docs": [], "error": ...}`: the agent then answers without documents, as before.

Chunk metadata (`kb_chunk_meta`: hidden / internal / superseded status, rewritten text, edited on the Tri thức page and by
C.5 publish) is read from Postgres on every search, like the gateway's `app.state.kb_meta` in-process; when the table
cannot be read the last good copy is used. `knowledge__reindex` (admin, never bound to the LLM) re-embeds the chunk
file into Qdrant with the model this process holds, after a C.5 publish.

Run: `python -m mcp_servers.knowledge.server` (stdio).
"""

from __future__ import annotations

import asyncio
import logging
import os
import threading
from collections.abc import Callable

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from config.env import load_env_file
from core.knowledge.retriever import RETRIEVERS, QdrantRetriever

load_env_file()  # Qdrant URL / model settings from .env (stdio children get only PASS_ENV)
logging.basicConfig(level=logging.WARNING)  # stdio: keep stderr quiet
READ = ToolAnnotations(readOnlyHint=True, idempotentHint=True)
ADMIN = ToolAnnotations(title="admin", readOnlyHint=False, destructiveHint=False, idempotentHint=True)
DEFAULT = os.environ.get("HARNESS_RAG") or "sparse_colbert"


def pg_meta(uri: str | None) -> Callable[[], dict[str, dict]]:
    """`meta_of` for `QdrantRetriever`: chunk_id → {status, rewrite_text} from `kb_chunk_meta`; the last good copy when
    the table cannot be read (no table in an eval schema → {})."""
    state: dict = {"conn": None, "last": {}, "warned": False}
    lock = threading.Lock()

    def read() -> dict[str, dict]:
        if not uri:
            return {}
        with lock:
            try:
                import psycopg

                if state["conn"] is None or state["conn"].closed:
                    state["conn"] = psycopg.connect(uri, autocommit=True, connect_timeout=2)
                rows = state["conn"].execute("SELECT chunk_id, status, rewrite_text FROM kb_chunk_meta").fetchall()
                state["last"] = {cid: {"status": st, "rewrite_text": rw} for cid, st, rw in rows}
            except Exception as exc:
                if state["conn"] is not None and getattr(state["conn"], "broken", False):
                    state["conn"] = None
                if not state["warned"]:
                    logging.warning("kb_chunk_meta unreadable (%s); using the last copy", type(exc).__name__)
                    state["warned"] = True
            return state["last"]

    return read


def reindex(retriever) -> dict:
    """Re-embed the chunk file into Qdrant with the retriever's loaded model (C.5 publish); same as the gateway's
    in-process `_hot_reindex_qdrant`."""
    retriever.warm_up()
    impl = retriever._impl
    if not hasattr(impl, "bge_model") or not hasattr(impl, "client"):
        return {"error": "not_supported"}
    from core.knowledge.sparse_colbert.impl.indexer import reindex_chunks

    with retriever._lock:
        res = reindex_chunks(bge_model=impl.bge_model, client=impl.client, write_report=False)
        if hasattr(impl, "bm25_encoder"):
            impl.bm25_encoder = res["bm25_encoder"]
    return {"collection": res["collection"], "points": res["points"]}


def build_server(retrievers: dict[str, object] | None = None, meta_of: Callable[[], dict] | None = None) -> FastMCP:
    """FastMCP app; `retrievers` = variant → object with async `search` (tests pass fakes); `meta_of` = chunk metadata
    for retrievers built here (default: `kb_chunk_meta` at `HARNESS_POSTGRES_URI`)."""
    loaded: dict[str, object] = dict(retrievers or {})
    meta_of = meta_of or pg_meta(os.environ.get("HARNESS_POSTGRES_URI"))
    mcp = FastMCP("mcp-knowledge", instructions="Shop policy and FAQ search (read-only).")

    def get(variant: str):
        if variant not in loaded:
            loaded[variant] = QdrantRetriever.named(variant, meta_of=meta_of)
        return loaded[variant]

    @mcp.tool(name="knowledge__search", annotations=READ)
    async def knowledge_search(query: str, variant: str | None = None) -> dict:
        """Tìm đoạn chính sách / FAQ cho câu khách hỏi. Trả `docs` (chunk_id, source_file, title, text, score) và
        `withheld` (mã đoạn nội bộ khớp câu hỏi nhưng không trả nội dung)."""
        name = variant or DEFAULT
        if name not in RETRIEVERS and name not in loaded:
            return {"docs": [], "error": "unknown_variant", "variant": name}
        retriever = get(name)
        try:
            docs = await retriever.search(query)
        except Exception as exc:  # QdrantRetriever already swallows its own errors; a fake may not
            return {"docs": [], "error": type(exc).__name__, "variant": name}
        return {"docs": [dict(d) for d in docs], "variant": name, "ms": getattr(retriever, "last_ms", None),
                "withheld": getattr(retriever, "last_withheld", [])}

    @mcp.tool(name="knowledge__candidates", annotations=READ)
    async def knowledge_candidates(query: str, variant: str | None = None, k: int = 12) -> dict:
        """Top `k` raw matches before the agent's rules (Tri thức "Thử tìm": why a chunk was dropped)."""
        name = variant or DEFAULT
        if name not in RETRIEVERS and name not in loaded:
            return {"rows": [], "error": "unknown_variant"}
        retriever = get(name)
        impl_of = getattr(retriever, "warm_up", None)
        try:
            if impl_of:
                await asyncio.to_thread(impl_of)
            impl = getattr(retriever, "_impl", None)
            rows = await asyncio.to_thread(impl.retrieve, query, max(1, min(k, 30))) if impl is not None else []
        except Exception as exc:
            return {"rows": [], "error": type(exc).__name__}
        keep = ("chunk_id", "source_file", "title", "text", "score", "maxsim_score")
        return {"rows": [{key: r.get(key) for key in keep} for r in rows]}

    @mcp.tool(name="knowledge__reindex", annotations=ADMIN)
    async def knowledge_reindex(variant: str | None = None) -> dict:
        """Admin: re-embed the chunk file into Qdrant (after a C.5 publish). Never bound to the LLM."""
        name = variant or DEFAULT
        if name not in RETRIEVERS and name not in loaded:
            return {"error": "unknown_variant"}
        try:
            return await asyncio.to_thread(reindex, get(name))
        except Exception as exc:
            return {"error": type(exc).__name__, "detail": str(exc)[:200]}

    mcp.warm = lambda: get(DEFAULT).warm_up()  # type: ignore[attr-defined]
    return mcp


mcp = build_server()

if __name__ == "__main__":
    try:
        mcp.warm()  # BGE-M3 load takes seconds: before the first call, not during it
    except Exception as exc:  # Qdrant down / no index: serve anyway, searches return no docs
        logging.warning("knowledge warm-up failed: %s", type(exc).__name__)
    mcp.run("stdio")
