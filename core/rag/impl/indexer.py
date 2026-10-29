"""Build the hybrid Qdrant collection; leaves the sparse baseline untouched."""

import json
from pathlib import Path

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from core.rag.config import (
    CHUNKS_FILE,
    COLLECTION_NAME,
    DENSE_MODEL_NAME,
    DENSE_VECTOR_NAME,
    QDRANT_URL,
    SPARSE_MODEL_NAME,
    SPARSE_VECTOR_NAME,
)


def load_chunks(path: Path) -> list[dict]:
    chunks = []
    with path.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON không hợp lệ tại dòng {line_no}") from exc
            missing = {"chunk_id", "source_file", "title", "text"} - chunk.keys()
            if missing:
                raise ValueError(f"Dòng {line_no} thiếu trường: {missing}")
            chunks.append(chunk)
    return chunks


def main() -> None:
    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(f"Không tìm thấy file chunks: {CHUNKS_FILE}")
    chunks = load_chunks(CHUNKS_FILE)
    if not chunks:
        raise ValueError("Không có chunk nào để index.")
    chunk_ids = [chunk["chunk_id"] for chunk in chunks]
    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("chunk_id bị trùng. Hãy sửa dữ liệu trước khi index.")

    sparse_encoder = SparseTextEmbedding(model_name=SPARSE_MODEL_NAME)
    dense_encoder = TextEmbedding(model_name=DENSE_MODEL_NAME)
    client = QdrantClient(url=QDRANT_URL)
    if client.collection_exists(COLLECTION_NAME):
        print(f"Xóa collection hybrid cũ: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={DENSE_VECTOR_NAME: models.VectorParams(size=384, distance=models.Distance.COSINE)},
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False)
            )
        },
    )

    texts = [f"{chunk['title']}\n{chunk['text']}" for chunk in chunks]
    dense_vectors = list(dense_encoder.embed(texts))
    sparse_vectors = list(sparse_encoder.embed(texts))
    points = []
    for index, (chunk, dense, sparse) in enumerate(zip(chunks, dense_vectors, sparse_vectors), start=1):
        points.append(
            models.PointStruct(
                id=index,
                vector={
                    DENSE_VECTOR_NAME: dense.tolist(),
                    SPARSE_VECTOR_NAME: models.SparseVector(
                        indices=sparse.indices.tolist(), values=sparse.values.tolist()
                    ),
                },
                payload={
                    "chunk_id": str(chunk["chunk_id"]).strip("[]"),
                    "source_file": chunk["source_file"],
                    "title": chunk["title"],
                    "text": chunk["text"],
                },
            )
        )
    client.upload_points(collection_name=COLLECTION_NAME, points=points, batch_size=64, wait=True)
    info = client.get_collection(COLLECTION_NAME)
    print(f"Collection: {COLLECTION_NAME}\nSố chunks đã nạp: {info.points_count}")
    print("Index hybrid dense + sparse hoàn tất.")


if __name__ == "__main__":
    main()
