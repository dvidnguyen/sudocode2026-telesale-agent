"""BM25 candidate retrieval followed by Qdrant ColBERT MaxSim reranking."""

from __future__ import annotations

from qdrant_client import models
from adapters.factory import vector_store

from core.knowledge.sparse_colbert.config import (
    BM25_VECTOR_NAME,
    COLLECTION_NAME,
    COLBERT_VECTOR_NAME,
    FINAL_TOP_K,
    SPARSE_CANDIDATE_LIMIT,
)
from core.knowledge.sparse_colbert.impl.encoders import (
    create_bm25_encoder,
    embed_bm25_query,
    encode_bge,
    load_bge_model,
)


class SparseColBERT:  # noqa: N801
    """Keep BM25 retrieval and rerank its candidates with BGE-M3 MaxSim."""

    def __init__(
        self,
        *,
        store=None,
        bge_model=None,
        candidate_limit: int = SPARSE_CANDIDATE_LIMIT,
        final_top_k: int = FINAL_TOP_K,
    ) -> None:
        self.candidate_limit = self._positive(candidate_limit, "candidate_limit")
        self.final_top_k = self._positive(final_top_k, "final_top_k")
        self.store = store if store is not None else vector_store()
        self.client, avg_len = self.store.current()
        self.bm25_encoder = create_bm25_encoder(avg_len) if avg_len else create_bm25_encoder()
        self.bge_model = bge_model if bge_model is not None else load_bge_model()
        if not self.client.collection_exists(COLLECTION_NAME):
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' does not exist. Run the ColBERT indexer first."
            )

    def points_count(self):
        self.refresh()
        return self.client.get_collection(COLLECTION_NAME).points_count

    def refresh(self):
        client, avg_len = self.store.current()
        if client is not self.client:
            encoder = create_bm25_encoder(avg_len)
            self.client, self.bm25_encoder = client, encoder

    def reindex(self, chunks):
        from .indexer import reindex_chunks
        result = reindex_chunks(chunks=chunks, store=self.store, bge_model=self.bge_model, write_report=False)
        self.client = self.store.current()[0]
        self.bm25_encoder = result["bm25_encoder"]
        return {k: result[k] for k in ("collection", "points")}

    @staticmethod
    def _positive(value: int, name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"{name} must be greater than or equal to 1.")
        return value

    def retrieve(
        self,
        query: str,
        top_k: int | None = None,
        *,
        candidate_limit: int | None = None,
    ) -> list[dict]:
        if not query or not query.strip():
            return []
        final_top_k = self._positive(
            self.final_top_k if top_k is None else top_k,
            "final_top_k",
        )
        limit = self._positive(
            self.candidate_limit if candidate_limit is None else candidate_limit,
            "candidate_limit",
        )
        query = query.strip()
        query_vectors = encode_bge(self.bge_model, [query], batch_size=1)
        colbert_query = query_vectors["colbert_vecs"][0].tolist()
        self.refresh()
        bm25_query = embed_bm25_query(self.bm25_encoder, query)
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=models.Prefetch(
                query=models.SparseVector(
                    indices=bm25_query.indices.tolist(),
                    values=bm25_query.values.tolist(),
                ),
                using=BM25_VECTOR_NAME,
                limit=limit,
            ),
            query=colbert_query,
            using=COLBERT_VECTOR_NAME,
            limit=final_top_k,
            with_payload=True,
            with_vectors=False,
        )
        return [
            {
                "chunk_id": str((point.payload or {}).get("chunk_id", "")).strip("[]"),
                "source_file": (point.payload or {}).get("source_file"),
                "title": (point.payload or {}).get("title"),
                "text": (point.payload or {}).get("text"),
                "maxsim_score": float(point.score or 0.0),
                "final_rank": rank,
            }
            for rank, point in enumerate(response.points, start=1)
        ]

    def debug_candidate_chunk_ids(
        self,
        query: str,
        *,
        candidate_limit: int | None = None,
    ) -> list[str]:
        """Return the BM25 prefetch candidates for evaluation diagnostics."""
        if not query or not query.strip():
            return []
        limit = self._positive(
            self.candidate_limit if candidate_limit is None else candidate_limit,
            "candidate_limit",
        )
        self.refresh()
        bm25_query = embed_bm25_query(self.bm25_encoder, query.strip())
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=models.SparseVector(
                indices=bm25_query.indices.tolist(),
                values=bm25_query.values.tolist(),
            ),
            using=BM25_VECTOR_NAME,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        return [
            str((point.payload or {}).get("chunk_id", "")).strip("[]")
            for point in response.points
        ]
