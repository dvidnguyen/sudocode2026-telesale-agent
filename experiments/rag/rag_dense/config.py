from pathlib import Path
import os

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHUNKS_FILE = PROJECT_ROOT / "experiments" / "rag" / "rag_dense" / "impl" / "chunks.jsonl"
EVALUATION_REPORT_FILE = (
    PROJECT_ROOT / "eval" / "reports" / "rag_eval_dense_ver_report.json"
)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_TIMEOUT_SECONDS = int(os.getenv("QDRANT_TIMEOUT_SECONDS", "300"))
COLLECTION_NAME = "telesale_policy_dense_colbert"

DENSE_VECTOR_NAME = "dense"
COLBERT_VECTOR_NAME = "colbert"

BGE_MODEL_NAME = "BAAI/bge-m3"
BGE_MAX_SEQ_LENGTH = 512
RETRIEVAL_CANDIDATE_LIMIT = int(os.getenv("RETRIEVAL_CANDIDATE_LIMIT", "15"))
DEFAULT_TOP_K = 5
