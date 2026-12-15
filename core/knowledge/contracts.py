from typing import Protocol, Any


class SearchBackend(Protocol):
    def retrieve(self, query: str, top_k: int | None = None) -> list[dict]: ...
    def reindex(self, chunks: list[dict]) -> dict: ...


class VectorStore(Protocol):
    def current(self) -> tuple[Any, float | None]: ...
    def revision(self) -> bytes | None: ...
    def replace(self, points: list, avg_len: float, previous: bytes | None) -> int: ...


RETRIEVERS = {  # --rag name → (module, class)
    "sparse_colbert": ("core.knowledge.sparse_colbert.impl.retriever", "SparseColBERT"),
}
