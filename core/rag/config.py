
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

CHUNKS_FILE = PROJECT_ROOT / "core" / "rag" / "impl" / "chunks.jsonl"

QDRANT_URL = "http://localhost:6333"

SPARSE_COLLECTION_NAME = "telesale_policy_sparse"
COLLECTION_NAME = "telesale_policy_hybrid"

SPARSE_VECTOR_NAME = "bm25"

SPARSE_MODEL_NAME = "Qdrant/bm25"
DENSE_VECTOR_NAME = "dense"
DENSE_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANK_CANDIDATE_MULTIPLIER = 4

DEFAULT_TOP_K = 5
