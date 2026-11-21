"""Dense+sparse candidate retrieval followed by BGE-M3 ColBERT MaxSim."""

from __future__ import annotations

from qdrant_client import QdrantClient, models

from experiments.rag.rag_hybrid_colbert.config import (
    COLLECTION_NAME,
    COLBERT_VECTOR_NAME,
    DEFAULT_TOP_K,
    DENSE_VECTOR_NAME,
    QDRANT_URL,
    QDRANT_TIMEOUT_SECONDS,
    RETRIEVAL_CANDIDATE_LIMIT,
    SPARSE_VECTOR_NAME,
)
from experiments.rag.rag_hybrid_colbert.impl.encoders import (
    encode_bge,
    lexical_weights_to_sparse_vector,
    load_bge_model,
)


class HybridColBERT:  # noqa: N801
    """Retrieve dense+sparse candidates and rank them by MaxSim, without RRF."""

    def __init__(self) -> None:
        self.client = QdrantClient(url=QDRANT_URL, timeout=QDRANT_TIMEOUT_SECONDS)
        self.bge_model = load_bge_model()
        if not self.client.collection_exists(COLLECTION_NAME):
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' does not exist. Run the ColBERT indexer first."
            )

    def retrieve(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[dict]:
        if not query or not query.strip():
            return []
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be greater than or equal to 1.")

        query_vectors = encode_bge(self.bge_model, [query.strip()], batch_size=1)
        dense_query = query_vectors["dense_vecs"][0].tolist()
        sparse_query = lexical_weights_to_sparse_vector(query_vectors["lexical_weights"][0])
        colbert_query = query_vectors["colbert_vecs"][0].tolist()
        candidate_limit = max(top_k, RETRIEVAL_CANDIDATE_LIMIT)
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[
                models.Prefetch(
                    query=dense_query,
                    using=DENSE_VECTOR_NAME,
                    limit=candidate_limit,
                ),
                models.Prefetch(
                    query=models.SparseVector(**sparse_query),
                    using=SPARSE_VECTOR_NAME,
                    limit=candidate_limit,
                ),
            ],
            query=colbert_query,
            using=COLBERT_VECTOR_NAME,
            limit=top_k,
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
