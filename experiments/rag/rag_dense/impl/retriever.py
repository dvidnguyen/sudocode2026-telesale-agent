"""Dense candidate retrieval followed by BGE-M3 ColBERT MaxSim reranking."""

from __future__ import annotations

from qdrant_client import QdrantClient, models

from experiments.rag.rag_dense.config import (
    COLBERT_VECTOR_NAME,
    COLLECTION_NAME,
    DEFAULT_TOP_K,
    DENSE_VECTOR_NAME,
    QDRANT_TIMEOUT_SECONDS,
    QDRANT_URL,
    RETRIEVAL_CANDIDATE_LIMIT,
)
from experiments.rag.rag_dense.impl.encoders import encode_bge, load_bge_model


class DenseColBERT:  # noqa: N801
    """Retrieve dense candidates and rerank them with ColBERT MaxSim."""

    def __init__(
        self,
        *,
        candidate_limit: int = RETRIEVAL_CANDIDATE_LIMIT,
        final_top_k: int = DEFAULT_TOP_K,
    ) -> None:
        self.candidate_limit = self._positive(candidate_limit, "candidate_limit")
        self.final_top_k = self._positive(final_top_k, "final_top_k")
        self.client = QdrantClient(url=QDRANT_URL, timeout=QDRANT_TIMEOUT_SECONDS)
        self.bge_model = load_bge_model()
        if not self.client.collection_exists(COLLECTION_NAME):
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' does not exist. Run the dense ColBERT indexer first."
            )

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
        query_vectors = encode_bge(self.bge_model, [query.strip()], batch_size=1)
        dense_query = query_vectors["dense_vecs"][0].tolist()
        colbert_query = query_vectors["colbert_vecs"][0].tolist()
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=models.Prefetch(
                query=dense_query,
                using=DENSE_VECTOR_NAME,
                limit=max(final_top_k, limit),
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
        """Return the dense prefetch candidates for evaluation diagnostics."""
        if not query or not query.strip():
            return []
        limit = self._positive(
            self.candidate_limit if candidate_limit is None else candidate_limit,
            "candidate_limit",
        )
        query_vectors = encode_bge(self.bge_model, [query.strip()], batch_size=1)
        dense_query = query_vectors["dense_vecs"][0].tolist()
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=dense_query,
            using=DENSE_VECTOR_NAME,
            limit=limit,
            with_payload=True,
            with_vectors=False,
        )
        return [
            str((point.payload or {}).get("chunk_id", "")).strip("[]")
            for point in response.points
        ]
