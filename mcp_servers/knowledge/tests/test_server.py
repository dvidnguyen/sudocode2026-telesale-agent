"""mcp-knowledge through the real protocol layer (in-memory transport) with a fake retriever, and `KnowledgeProxy`
as the agent's `Retriever` over it."""

from __future__ import annotations

from core.knowledge.retriever import Doc, FakeRetriever
from core.mcp.client import MCPClient
from core.mcp.proxies import KnowledgeProxy
from mcp_servers.knowledge.server import build_server

DOC = Doc(chunk_id="DT-01", source_file="policy/doi_tra.md", title="Đổi trả", text="Đổi trả trong 7 ngày.", score=0.81)


class Broken:
    async def search(self, query: str):
        raise RuntimeError("qdrant down")


async def test_search_is_read_only_and_returns_the_retriever_docs():
    fake = FakeRetriever(docs=[DOC])
    with MCPClient({"knowledge": build_server({"fake": fake})}) as client:
        tools = {t["name"]: t for t in await client.list_tools("knowledge")}
        assert set(tools) == {"knowledge__search", "knowledge__candidates", "knowledge__reindex"}
        assert tools["knowledge__search"]["read_only"] and tools["knowledge__candidates"]["read_only"]
        proxy = KnowledgeProxy(client, variant="fake")
        assert await proxy.search("đổi trả mấy ngày") == [dict(DOC)]
        assert fake.queries == ["đổi trả mấy ngày"]


async def test_failures_give_no_docs_not_an_error():
    with MCPClient({"knowledge": build_server({"broken": Broken()})}) as client:
        assert await KnowledgeProxy(client, variant="broken").search("ship bao lâu") == []
        assert await KnowledgeProxy(client, variant="no-such-variant").search("ship bao lâu") == []
        data = await client.call("knowledge", "knowledge__search", {"query": "x", "variant": "no-such-variant"})
        assert data["error"] == "unknown_variant"


async def test_candidates_come_from_the_raw_retriever():
    class Impl:
        def retrieve(self, query, top_k):
            return [{"chunk_id": "NB-01", "source_file": "noi_bo.md", "title": "x", "text": "y", "maxsim_score": 0.9}][:top_k]

    fake = FakeRetriever(docs=[DOC])
    fake._impl = Impl()  # type: ignore[attr-defined]
    with MCPClient({"knowledge": build_server({"fake": fake})}) as client:
        rows = await KnowledgeProxy(client, variant="fake").raw("q", 5)
        assert rows[0]["chunk_id"] == "NB-01" and rows[0]["maxsim_score"] == 0.9


async def test_chunk_metadata_hides_chunks_like_the_gateway(monkeypatch):
    """Retrievers the server builds read chunk metadata (hidden status, rewritten text), as the gateway's do."""
    from core.knowledge.retriever import QdrantRetriever
    from mcp_servers.knowledge import server

    class Impl:
        def retrieve(self, query, top_k):
            return [{"chunk_id": "A", "source_file": "a.md", "title": "a", "text": "old", "maxsim_score": 9.0},
                    {"chunk_id": "B", "source_file": "b.md", "title": "b", "text": "b", "maxsim_score": 8.0}]

    monkeypatch.setattr(server.QdrantRetriever, "named", classmethod(lambda cls, name, **kw: QdrantRetriever(Impl, **kw)))
    meta = {"A": {"status": "hieu_luc", "rewrite_text": "new"}, "B": {"status": "an", "rewrite_text": None}}
    with MCPClient({"knowledge": server.build_server(meta_of=lambda: meta)}) as client:
        docs = await KnowledgeProxy(client, variant="sparse_colbert").search("q")
    assert [d["chunk_id"] for d in docs] == ["A"] and docs[0]["text"] == "new"


def test_pg_meta_keeps_the_last_copy_when_postgres_is_unreachable():
    from mcp_servers.knowledge.server import pg_meta

    assert pg_meta(None)() == {}
    assert pg_meta("postgresql://nobody@127.0.0.1:1/x")() == {}
