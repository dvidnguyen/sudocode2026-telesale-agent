"""Build the sparse BM25 + BGE-M3 ColBERT collection."""

import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

from qdrant_client import QdrantClient, models

from core.knowledge.sparse_colbert.config import (
    BGE_SPARSE_VECTOR_NAME,
    CHUNKS_FILE,
    COLLECTION_NAME,
    COLBERT_VECTOR_NAME,
    DENSE_VECTOR_NAME,
    EVALUATION_REPORT_FILE,
    QDRANT_URL,
    QDRANT_TIMEOUT_SECONDS,
    BM25_VECTOR_NAME,
)
from core.knowledge.sparse_colbert.impl.encoders import (
    average_segmented_length,
    create_bm25_encoder,
    embed_bm25_documents,
    encode_bge,
    format_chunk_text,
    lexical_weights_to_sparse_vector,
    load_bge_model,
)


def load_chunks(path: Path) -> list[dict[str, Any]]:
    chunks = []
    with path.open("r", encoding="utf-8") as source:
        for line_no, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                chunk = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at line {line_no} in {path}") from exc
            missing = {"chunk_id", "source_file", "source_note", "title", "text"} - chunk.keys()
            if missing:
                raise ValueError(f"Line {line_no} is missing fields: {sorted(missing)}")
            chunks.append(chunk)
    return chunks


def reindex_chunks(
    *,
    chunks: list[dict[str, Any]] | None = None,
    bge_model: Any | None = None,
    client: QdrantClient | None = None,
    write_report: bool = True,
) -> dict[str, Any]:
    """(Re)build the Qdrant policy collection; reuses `bge_model`/`client` when provided."""
    if chunks is None:
        if not CHUNKS_FILE.exists():
            raise FileNotFoundError(f"Chunks file does not exist: {CHUNKS_FILE}")
        chunks = load_chunks(CHUNKS_FILE)
    if not chunks:
        raise ValueError("No chunks to index.")
    chunk_ids = [chunk["chunk_id"] for chunk in chunks]
    if len(chunk_ids) != len(set(chunk_ids)):
        raise ValueError("Duplicate chunk_id values; fix the input before indexing.")

    texts = [
        format_chunk_text(chunk["source_note"], chunk["title"], chunk["text"])
        for chunk in chunks
    ]
    embedding_started_at = perf_counter()
    model = bge_model if bge_model is not None else load_bge_model()
    bge_vectors = encode_bge(model, texts)
    bm25_encoder = create_bm25_encoder(average_segmented_length(texts))
    bm25_vectors = embed_bm25_documents(bm25_encoder, texts)
    if any(
        len(bge_vectors[key]) != len(chunks)
        for key in ("dense_vecs", "lexical_weights", "colbert_vecs")
    ):
        raise RuntimeError("BGE-M3 output count does not match the number of chunks.")
    if len(bm25_vectors) != len(chunks):
        raise RuntimeError("BM25 output count does not match the number of chunks.")
    embedding_ms = round((perf_counter() - embedding_started_at) * 1000, 3)

    indexing_started_at = perf_counter()
    qdrant = client if client is not None else QdrantClient(url=QDRANT_URL, timeout=QDRANT_TIMEOUT_SECONDS)
    if qdrant.collection_exists(COLLECTION_NAME):
        qdrant.delete_collection(COLLECTION_NAME)
    qdrant.create_collection(
        collection_name=COLLECTION_NAME,
        vectors_config={
            DENSE_VECTOR_NAME: models.VectorParams(
                size=len(bge_vectors["dense_vecs"][0]),
                distance=models.Distance.COSINE,
            ),
            COLBERT_VECTOR_NAME: models.VectorParams(
                size=len(bge_vectors["colbert_vecs"][0][0]),
                distance=models.Distance.COSINE,
                multivector_config=models.MultiVectorConfig(
                    comparator=models.MultiVectorComparator.MAX_SIM
                ),
            ),
        },
        sparse_vectors_config={
            BM25_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False),
                modifier=models.Modifier.IDF,
            ),
            BGE_SPARSE_VECTOR_NAME: models.SparseVectorParams(
                index=models.SparseIndexParams(on_disk=False)
            ),
        },
    )

    points = []
    for index, chunk in enumerate(chunks):
        bm25 = bm25_vectors[index]
        points.append(
            models.PointStruct(
                id=index + 1,
                vector={
                    BM25_VECTOR_NAME: models.SparseVector(
                        indices=bm25.indices.tolist(),
                        values=bm25.values.tolist(),
                    ),
                    BGE_SPARSE_VECTOR_NAME: models.SparseVector(
                        **lexical_weights_to_sparse_vector(bge_vectors["lexical_weights"][index])
                    ),
                    DENSE_VECTOR_NAME: bge_vectors["dense_vecs"][index].tolist(),
                    COLBERT_VECTOR_NAME: bge_vectors["colbert_vecs"][index].tolist(),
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

    qdrant.upload_points(
        collection_name=COLLECTION_NAME,
        points=points,
        batch_size=1,
        wait=True,
    )
    indexing_ms = round((perf_counter() - indexing_started_at) * 1000, 3)

    if write_report:
        offline_report = json.loads(EVALUATION_REPORT_FILE.read_text(encoding="utf-8"))
        offline_efficiency = offline_report.get("offline_efficiency")
        if not isinstance(offline_efficiency, dict):
            raise ValueError(f"Missing offline_efficiency in {EVALUATION_REPORT_FILE}")
        offline_efficiency["embedding_ms"] = embedding_ms
        offline_efficiency["indexing_ms"] = indexing_ms
        stages = ("ingestion_ms", "chunking_ms", "embedding_ms", "indexing_ms")
        offline_efficiency["complete"] = all(
            isinstance(offline_efficiency.get(stage), (int, float)) for stage in stages
        )
        offline_efficiency["total_ms"] = (
            round(sum(offline_efficiency[stage] for stage in stages), 3)
            if offline_efficiency["complete"]
            else None
        )
        offline_efficiency["unit"] = "ms"
        EVALUATION_REPORT_FILE.write_text(
            json.dumps(offline_report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        "collection": COLLECTION_NAME,
        "points": qdrant.count(COLLECTION_NAME, exact=True).count,  # points_count is approximate
        "bm25_encoder": bm25_encoder,
        "embedding_ms": embedding_ms,
        "indexing_ms": indexing_ms,
    }


def main() -> None:
    # --no-report: leave the tracked timing report in eval/reports untouched (scripts/init_data.sh)
    result = reindex_chunks(write_report="--no-report" not in sys.argv[1:])
    print(f"Collection: {result['collection']} | Points: {result['points']}")


if __name__ == "__main__":
    main()
