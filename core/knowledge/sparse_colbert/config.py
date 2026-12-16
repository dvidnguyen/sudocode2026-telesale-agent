from pathlib import Path
import os

from core.btc.shop import index_file, rag_collection

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CHUNKS_FILE = index_file(PROJECT_ROOT / "core" / "knowledge" / "sparse_colbert" / "impl" / "chunks.jsonl")
EVALUATION_REPORT_FILE = (
    PROJECT_ROOT / "eval" / "reports" / "rag_eval_sparse_colbert_ver_report.json"
)

QDRANT_URL = os.getenv("QDRANT_URL", "http://localhost:6333")
QDRANT_TIMEOUT_SECONDS = int(os.getenv("QDRANT_TIMEOUT_SECONDS", "300"))
COLLECTION_NAME = rag_collection("telesale_policy_sparse_colbert")

BM25_VECTOR_NAME = "bm25"
DENSE_VECTOR_NAME = "dense"
BGE_SPARSE_VECTOR_NAME = "bge_sparse"
COLBERT_VECTOR_NAME = "colbert"

BGE_MODEL_NAME = "BAAI/bge-m3"
BGE_MAX_SEQ_LENGTH = 512
SPARSE_CANDIDATE_LIMIT = int(os.getenv("SPARSE_CANDIDATE_LIMIT", "15"))
FINAL_TOP_K = int(os.getenv("FINAL_TOP_K", "5"))
