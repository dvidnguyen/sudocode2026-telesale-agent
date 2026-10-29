
from qdrant_client import QdrantClient
from fastembed import SparseTextEmbedding
from qdrant_client.models import SparseVector

from core.rag.config import (
    QDRANT_URL,
    SPARSE_COLLECTION_NAME,
    SPARSE_VECTOR_NAME,
    SPARSE_MODEL_NAME,
    DEFAULT_TOP_K,
)


class SparseRetriever:
    def __init__(self):
        self.client = QdrantClient(url=QDRANT_URL)

        self.encoder = SparseTextEmbedding(
            model_name=SPARSE_MODEL_NAME
        )

        if not self.client.collection_exists(SPARSE_COLLECTION_NAME):
            raise RuntimeError(
                f"Collection '{SPARSE_COLLECTION_NAME}' chưa tồn tại. "
                "Hãy chạy indexer.py trước."
            )

    def retrieve(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
    ) -> list[dict]:
        if not query or not query.strip():
            return []

        if top_k < 1:
            raise ValueError("top_k phải lớn hơn hoặc bằng 1.")

        # Mã hóa câu hỏi bằng query encoder của BM25.
        query_vector = next(
            self.encoder.query_embed([query.strip()])
        )

        # Tìm kiếm bằng sparse vector trong Qdrant.
        response = self.client.query_points(
            collection_name=SPARSE_COLLECTION_NAME,
            query=SparseVector(
                indices=query_vector.indices.tolist(),
                values=query_vector.values.tolist(),
            ),
            using=SPARSE_VECTOR_NAME,
            limit=top_k,
            with_payload=True,
            with_vectors=False,
        )   

        results = []

        for point in response.points:
            payload = point.payload or {}

            results.append(
                {
                    "chunk_id": str(payload.get("chunk_id", "")).strip("[]"),
                    "source_file": payload.get("source_file"),
                    "title": payload.get("title"),
                    "text": payload.get("text"),
                    "score": point.score,
                }
            )

        return results


if __name__ == "__main__":
    retriever = SparseRetriever()

    question = "Đổi size lần đầu có mất phí không?"
    results = retriever.retrieve(question, top_k=5)

    print(f"\nCâu hỏi: {question}")
    print(f"Số kết quả: {len(results)}")

    for rank, item in enumerate(results, start=1):
        print(f"\n{'=' * 60}")
        print(f"Rank: {rank}")
        print(f"Chunk ID: {item['chunk_id']}")
        print(f"Title: {item['title']}")
        print(f"Score: {item['score']}")
        print(f"Text: {item['text']}")
