
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CHUNKS_FILE = PROJECT_ROOT / "core" / "rag" / "impl" / "chunks.jsonl"

QDRANT_URL = "http://localhost:6333"

COLLECTION_NAME = "telesale_policy_sparse"

SPARSE_VECTOR_NAME = "bm25"

SPARSE_MODEL_NAME = "Qdrant/bm25"

DEFAULT_TOP_K = 5
