
from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parents[3]

CHUNKS_FILE = PROJECT_ROOT / "experiments" / "rag" / "rag_hybric" / "impl" / "chunks.jsonl"
EVALUATION_REPORT_FILE = (
    PROJECT_ROOT / "eval" / "reports" / "rag_eval_hybric_ver_report.json"
)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")

COLLECTION_NAME = "telesale_policy_hybrid"

SPARSE_VECTOR_NAME = "bm25"

SPARSE_MODEL_NAME = "Qdrant/bm25"
DENSE_VECTOR_NAME = "dense"
DENSE_MODEL_NAME = "BAAI/bge-m3"
DENSE_MAX_SEQ_LENGTH = 512
RETRIEVAL_CANDIDATE_LIMIT = 15

DEFAULT_TOP_K = 5
