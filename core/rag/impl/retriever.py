"""Hybrid dense+sparse retrieval with dense-vector reranking."""

from __future__ import annotations

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from core.rag.config import (
    COLLECTION_NAME,
    DEFAULT_TOP_K,
    DENSE_MODEL_NAME,
    DENSE_VECTOR_NAME,
    QDRANT_URL,
    RERANK_CANDIDATE_MULTIPLIER,
    SPARSE_MODEL_NAME,
    SPARSE_VECTOR_NAME,
)


class HybridRetriever:
    """Fuse dense and BM25 results with RRF, then rerank by dense similarity."""

    def __init__(self) -> None:
        self.client = QdrantClient(url=QDRANT_URL)
        self.sparse_encoder = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)
        self.dense_encoder = TextEmbedding(model_name=DENSE_MODEL_NAME)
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
        dense_vector = next(self.dense_encoder.query_embed([query])).tolist()
        sparse_vector = next(self.sparse_encoder.query_embed([query]))
        candidate_limit = max(top_k, top_k * RERANK_CANDIDATE_MULTIPLIER)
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
            limit=candidate_limit,
            with_payload=True,
            with_vectors=[DENSE_VECTOR_NAME],
        )

        # RRF creates a broad candidate pool. Re-score those candidates against
        # the query using cosine similarity from the same multilingual encoder.
        query_norm = sum(value * value for value in dense_vector) ** 0.5
        results = []
        for point in response.points:
            payload = point.payload or {}
            vectors = point.vector or {}
            document_vector = vectors.get(DENSE_VECTOR_NAME)
            if isinstance(document_vector, dict):
                document_vector = document_vector.get("default")
            if not document_vector or not query_norm:
                rerank_score = float(point.score or 0.0)
            else:
                doc_norm = sum(value * value for value in document_vector) ** 0.5
                dot = sum(a * b for a, b in zip(dense_vector, document_vector))
                rerank_score = dot / (query_norm * doc_norm) if doc_norm else 0.0
            results.append(
                {
                    "chunk_id": str(payload.get("chunk_id", "")).strip("[]"),
                    "source_file": payload.get("source_file"),
                    "title": payload.get("title"),
                    "text": payload.get("text"),
                    "score": rerank_score,
                    "rerank_score": rerank_score,
                    "fusion_score": point.score,
                }
            )
        results.sort(key=lambda item: item["rerank_score"], reverse=True)
        return results[:top_k]


if __name__ == "__main__":
    retriever = HybridRetriever()
    question = "Đổi size lần đầu có mất phí không?"
    results = retriever.retrieve(question, top_k=5)
    print(f"\nCâu hỏi: {question}\nSố kết quả: {len(results)}")
    for rank, item in enumerate(results, start=1):
        print(f"\n{'=' * 60}\nRank: {rank}\nChunk ID: {item['chunk_id']}")
        print(f"Title: {item['title']}\nScore: {item['score']}\nText: {item['text']}")
