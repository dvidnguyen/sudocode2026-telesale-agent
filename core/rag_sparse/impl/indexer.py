
import json
import sys
from pathlib import Path

from qdrant_client import QdrantClient, models
from fastembed import SparseTextEmbedding

from core.rag.config import (
    CHUNKS_FILE,
    QDRANT_URL,
    SPARSE_COLLECTION_NAME,
    SPARSE_VECTOR_NAME,
    SPARSE_MODEL_NAME,
)


def load_chunks(path: Path) -> list[dict]:
    """Đọc từng chunk từ file JSONL."""
    chunks = []

    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue

            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"JSON không hợp lệ tại dòng {line_no}"
                ) from exc

            required_fields = {
                "chunk_id",
                "source_file",
                "title",
                "text",
            }

            missing = required_fields - chunk.keys()
            if missing:
                raise ValueError(
                    f"Dòng {line_no} thiếu trường: {missing}"
                )

            chunks.append(chunk)

    return chunks


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    if not CHUNKS_FILE.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file chunks: {CHUNKS_FILE}"
        )

    chunks = load_chunks(CHUNKS_FILE)

    if not chunks:
        raise ValueError("Không có chunk nào để index.")

    # Kiểm tra ID chunk không bị trùng.
    chunk_ids = [chunk["chunk_id"] for chunk in chunks]

    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError(
            "chunk_id bị trùng. Hãy sửa dữ liệu trước khi index."
        )

    print(f"Đã đọc {len(chunks)} chunks.")

    # Khởi tạo sparse encoder BM25.
    sparse_encoder = SparseTextEmbedding(
        model_name=SPARSE_MODEL_NAME
    )

    # Kết nối Qdrant.
    client = QdrantClient(url=QDRANT_URL)

    # Nếu collection đã tồn tại, xóa để tạo lại từ đầu.
    if client.collection_exists(SPARSE_COLLECTION_NAME):
        print(f"Xóa collection cũ: {SPARSE_COLLECTION_NAME}")
        client.delete_collection(SPARSE_COLLECTION_NAME)

    # Tạo collection chỉ có sparse vector.
    client.create_collection(
        collection_name=SPARSE_COLLECTION_NAME,
        sparse_vectors_config={
            SPARSE_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(
                    on_disk=False
                )
            )
        },
    )

    # Mã hóa nội dung chunk thành sparse vectors.
    texts = [
        f"{chunk['title']}\n{chunk['text']}"
        for chunk in chunks
    ]

    sparse_vectors = list(
        sparse_encoder.embed(texts)
    )

    # Ghi các điểm dữ liệu vào Qdrant.
    points = []

    for i, (chunk, vector) in enumerate(
        zip(chunks, sparse_vectors)
    ):
        points.append(
            models.PointStruct(
                id=i + 1,
                vector={
                    SPARSE_VECTOR_NAME: models.SparseVector(
                        indices=vector.indices.tolist(),
                        values=vector.values.tolist(),
                    )
                },
                payload={
                    # Chuẩn hóa cả chunks.jsonl cũ còn lưu ID dạng [DT-03].
                    "chunk_id": str(chunk["chunk_id"]).strip("[]"),
                    "source_file": chunk["source_file"],
                    "title": chunk["title"],
                    "text": chunk["text"],
                },
            )
        )

    client.upload_points(
        collection_name=SPARSE_COLLECTION_NAME,
        points=points,
        batch_size=64,
        wait=True,
    )

    info = client.get_collection(SPARSE_COLLECTION_NAME)

    print(f"Collection: {SPARSE_COLLECTION_NAME}")
    print(f"Số chunks đã nạp: {info.points_count}")
    print("Index sparse BM25 hoàn tất.")


if __name__ == "__main__":
    main()
