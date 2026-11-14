"""Build the hybrid Qdrant collection; leaves the sparse baseline untouched."""

import json
from time import perf_counter
from pathlib import Path

from qdrant_client import QdrantClient, models

from experiments.rag.rag_hybric.config import (
    CHUNKS_FILE,
    COLLECTION_NAME,
    DENSE_MODEL_NAME,
    DENSE_MAX_SEQ_LENGTH,
    DENSE_VECTOR_NAME,
    EVALUATION_REPORT_FILE,
    QDRANT_URL,
    SPARSE_VECTOR_NAME,
)
from experiments.rag.rag_hybric.impl.encoders import (
    average_segmented_length,
    create_bm25_encoder,
    embed_documents,
    format_chunk_text,
    load_dense_encoder,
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
            missing = {"chunk_id", "source_file", "source_note", "title", "text"} - chunk.keys()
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

    offline_report = json.loads(EVALUATION_REPORT_FILE.read_text(encoding="utf-8"))
    offline_efficiency = offline_report.get("offline_efficiency")
    if not isinstance(offline_efficiency, dict):
        raise ValueError(f"Missing offline_efficiency in {EVALUATION_REPORT_FILE}")

    embedding_started_at = perf_counter()
    dense_encoder = load_dense_encoder(DENSE_MODEL_NAME, DENSE_MAX_SEQ_LENGTH)
    texts = [
        format_chunk_text(chunk["source_note"], chunk["title"], chunk["text"])
        for chunk in chunks
    ]
    dense_vectors = dense_encoder.encode(
        texts,
        batch_size=8,
        normalize_embeddings=True,
        convert_to_numpy=True,
        show_progress_bar=True,
    )
    avg_len = average_segmented_length(texts)
    sparse_encoder = create_bm25_encoder(avg_len=avg_len)
    sparse_vectors = embed_documents(sparse_encoder, texts)
    embedding_ms = round((perf_counter() - embedding_started_at) * 1000, 3)

    indexing_started_at = perf_counter()
    client = QdrantClient(url=QDRANT_URL)
    if client.collection_exists(COLLECTION_NAME):
        print(f"Xóa collection hybrid cũ: {COLLECTION_NAME}")
        client.delete_collection(COLLECTION_NAME)
    client.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            DENSE_VECTOR_NAME: models.VectorParams(
                size=int(dense_vectors.shape[1]), distance=models.Distance.COSINE
            )
        },
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False),
                modifier=models.Modifier.IDF,
            )
        },
    )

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
                    "source_note": chunk["source_note"],
                    "title": chunk["title"],
                    "text": chunk["text"],
                },
            )
        )
    client.upload_points(collection_name=COLLECTION_NAME, points=points, batch_size=64, wait=True)
    info = client.get_collection(COLLECTION_NAME)
    offline_efficiency["embedding_ms"] = embedding_ms
    offline_efficiency["indexing_ms"] = round(
        (perf_counter() - indexing_started_at) * 1000, 3
    )
    offline_stages = ("ingestion_ms", "chunking_ms", "embedding_ms", "indexing_ms")
    offline_efficiency["complete"] = all(
        isinstance(offline_efficiency.get(stage), (int, float))
        for stage in offline_stages
    )
    offline_efficiency["total_ms"] = (
        round(sum(offline_efficiency[stage] for stage in offline_stages), 3)
        if offline_efficiency["complete"]
        else None
    )
    offline_efficiency["unit"] = "ms"
    EVALUATION_REPORT_FILE.write_text(
        json.dumps(offline_report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Collection: {COLLECTION_NAME}\nSố chunks đã nạp: {info.points_count}")
    print("Index hybrid dense + sparse hoàn tất.")


if __name__ == "__main__":
    main()
