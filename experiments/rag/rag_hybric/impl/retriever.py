"""Hybrid sparse+dense retrieval with RRF ranking."""

from __future__ import annotations

from qdrant_client import QdrantClient, models
from experiments.rag.rag_hybric.impl.encoders import load_dense_encoder, create_bm25_encoder, embed_query

from experiments.rag.rag_hybric.config import (
    COLLECTION_NAME,
    DEFAULT_TOP_K,
    DENSE_MODEL_NAME,
    DENSE_MAX_SEQ_LENGTH,
    DENSE_VECTOR_NAME,
    QDRANT_URL,
    RETRIEVAL_CANDIDATE_LIMIT,
    SPARSE_VECTOR_NAME,
)


class HybridRetriever:
    """Fuse dense and BM25 results with RRF and return its top-k directly."""

    def __init__(self) -> None:
        self.client = QdrantClient(url=QDRANT_URL)
        self.sparse_encoder = create_bm25_encoder()
        self.dense_encoder = load_dense_encoder(DENSE_MODEL_NAME, DENSE_MAX_SEQ_LENGTH)
        if not self.client.collection_exists(COLLECTION_NAME):
            raise RuntimeError(
                f"Collection '{COLLECTION_NAME}' chưa tồn tại. Hãy chạy indexer.py trước."
            )

    def retrieve(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[dict]:
        if not query or not query.strip():
            return []
        if top_k < 1:
            raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

        query = query.strip()
        dense_vector = self.dense_encoder.encode(
            query,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        ).tolist()
        sparse_vector = embed_query(self.sparse_encoder, query)
        candidate_limit = max(top_k, RETRIEVAL_CANDIDATE_LIMIT)
        response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            prefetch=[
                models.Prefetch(query=dense_vector, using=DENSE_VECTOR_NAME, limit=candidate_limit),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=sparse_vector.indices.tolist(),
                        values=sparse_vector.values.tolist(),
                    ),
                    using=SPARSE_VECTOR_NAME,
                    limit=candidate_limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=top_k,
            with_payload=True,
            with_vectors=False,
        )

        results = []
        for rank, point in enumerate(response.points, start=1):
            payload = point.payload or {}
            results.append(
                {
                    "chunk_id": str(payload.get("chunk_id", "")).strip("[]"),
                    "source_file": payload.get("source_file"),
                    "title": payload.get("title"),
                    "text": payload.get("text"),
                    "score": float(point.score or 0.0),
                    "rrf_score": float(point.score or 0.0),
                    "final_rank": rank,
                }
            )
        return results

    def debug_branch_results(self, query: str, limit: int = RETRIEVAL_CANDIDATE_LIMIT) -> dict[str, list[dict]]:
        """Fetch standalone BM25 and dense rankings for readable evaluation logs."""
        if not query or not query.strip():
            return {"bm25": [], "dense": []}
        query = query.strip()
        sparse_vector = embed_query(self.sparse_encoder, query)
        dense_vector = self.dense_encoder.encode(
            query,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        ).tolist()
        sparse_response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=models.SparseVector(
                indices=sparse_vector.indices.tolist(),
                values=sparse_vector.values.tolist(),
            ),
            using=SPARSE_VECTOR_NAME,
            limit=limit,
            with_payload=True,
        )
        dense_response = self.client.query_points(
            collection_name=COLLECTION_NAME,
            query=dense_vector,
            using=DENSE_VECTOR_NAME,
            limit=limit,
            with_payload=True,
        )

        def as_rows(points: list) -> list[dict]:
            rows = []
            for point in points:
                payload = point.payload or {}
                rows.append({
                    "chunk_id": str(payload.get("chunk_id", "")).strip("[]"),
                    "source_file": payload.get("source_file"),
                    "title": payload.get("title"),
                    "text": payload.get("text"),
                    "score": float(point.score or 0.0),
                })
            return rows

        return {
            "bm25": as_rows(sparse_response.points),
            "dense": as_rows(dense_response.points),
        }


if __name__ == "__main__":
    retriever = HybridRetriever()
    question = "Đổi size lần đầu có mất phí không?"
    results = retriever.retrieve(question, top_k=5)
    print(f"\nCâu hỏi: {question}\nSố kết quả: {len(results)}")
    for rank, item in enumerate(results, start=1):
        print(f"\n{'=' * 60}\nRank: {rank}\nChunk ID: {item['chunk_id']}")
        print(f"Title: {item['title']}\nScore: {item['score']}\nText: {item['text']}")
