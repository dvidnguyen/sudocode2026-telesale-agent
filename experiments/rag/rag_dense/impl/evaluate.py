"""Evaluate dense candidate retrieval and ColBERT reranking."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[4]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.knowledge.rag_eval import evaluate_retrieval, load_questions  # noqa: E402
from experiments.rag.rag_dense.config import (  # noqa: E402
    BGE_MAX_SEQ_LENGTH,
    BGE_MODEL_NAME,
    COLLECTION_NAME,
    DEFAULT_TOP_K,
    EVALUATION_REPORT_FILE,
    QDRANT_TIMEOUT_SECONDS,
    RETRIEVAL_CANDIDATE_LIMIT,
)
from experiments.rag.rag_dense.impl.retriever import DenseColBERT  # noqa: E402

QA_FILE = PROJECT_ROOT / "BTC-Data-Vong1-TEAMS" / "rag" / "qa_labeled.json"
OFFLINE_STAGES = ("ingestion_ms", "chunking_ms", "embedding_ms", "indexing_ms")


def load_offline_efficiency() -> dict[str, Any]:
    if not EVALUATION_REPORT_FILE.exists():
        return {
            **{stage: None for stage in OFFLINE_STAGES},
            "total_ms": None,
            "unit": "ms",
            "complete": False,
        }
    report = json.loads(EVALUATION_REPORT_FILE.read_text(encoding="utf-8"))
    if not isinstance(report, dict):
        raise ValueError(
            f"Evaluation report must contain a JSON object: {EVALUATION_REPORT_FILE}"
        )
    metrics = report.get("offline_efficiency")
    if not isinstance(metrics, dict):
        return {
            **{stage: None for stage in OFFLINE_STAGES},
            "total_ms": None,
            "unit": "ms",
            "complete": False,
        }
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate dense ColBERT retrieval.")
    parser.add_argument("--qa", type=Path, default=QA_FILE)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("eval/reports/rag_results_dense_ver.json"),
    )
    parser.add_argument(
        "--report-out",
        type=Path,
        default=Path("eval/reports/rag_eval_dense_ver_report.json"),
    )
    parser.add_argument("--top-k", type=int, default=max(DEFAULT_TOP_K, 5))
    args = parser.parse_args()
    if args.top_k < 5:
        parser.error("--top-k must be at least 5 to calculate Recall@5")

    questions = load_questions(args.qa)
    retriever = DenseColBERT()
    collection_info = retriever.client.get_collection(COLLECTION_NAME)
    if not collection_info.points_count:
        raise RuntimeError(
            f"Collection '{COLLECTION_NAME}' is empty. Run the indexer successfully before evaluation."
        )
    if questions:
        retriever.retrieve(questions[0]["question"], top_k=args.top_k)
    results: dict[str, dict[str, Any]] = {}
    for index, question in enumerate(questions, start=1):
        started_at = perf_counter()
        retrieved = retriever.retrieve(question["question"], top_k=args.top_k)
        retrieval_time_ms = round((perf_counter() - started_at) * 1000, 3)
        candidate_chunk_ids = retriever.debug_candidate_chunk_ids(
            question["question"],
            candidate_limit=max(args.top_k, RETRIEVAL_CANDIDATE_LIMIT),
        )
        results[question["qid"]] = {
            "retrieved_chunk_ids": [item["chunk_id"] for item in retrieved],
            "abstained": False,
            "answer": "",
            "retrieval_time_ms": retrieval_time_ms,
            "retrieval_stages": {
                "dense_candidate_chunk_ids": candidate_chunk_ids,
                "colbert_maxsim_top_k_chunk_ids": [
                    item["chunk_id"] for item in retrieved
                ],
            },
        }
        print(f"[{index}/{len(questions)}] {question['qid']}: {len(retrieved)} results")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report = {
        "offline_efficiency": load_offline_efficiency(),
        **evaluate_retrieval(questions, results),
    }
    timed_rows = [
        row for row in results.values()
        if isinstance(row["retrieval_time_ms"], (int, float))
    ]
    report["mean_retrieval_time_ms"] = round(
        sum(row["retrieval_time_ms"] for row in timed_rows) / len(timed_rows), 3
    ) if timed_rows else None
    report["mean_online_efficiency_ms"] = report["mean_retrieval_time_ms"]
    report["retrieval_config"] = {
        "collection": COLLECTION_NAME,
        "qdrant_timeout_seconds": QDRANT_TIMEOUT_SECONDS,
        "candidate_retrieval": "BGE-M3 dense only",
        "candidate_limit": max(args.top_k, RETRIEVAL_CANDIDATE_LIMIT),
        "reranker_model": BGE_MODEL_NAME,
        "reranker": "BGE-M3 ColBERT MaxSim in Qdrant",
        "bge_max_seq_length": BGE_MAX_SEQ_LENGTH,
        "final_top_k": args.top_k,
        "query_encoding": "One BGE-M3 forward for dense and ColBERT vectors",
        "warmup_queries_excluded": 1 if questions else 0,
        "retrieval_time_scope": (
            "Measured from immediately before calling retrieve(query, top_k) until its "
            "result list is returned. Includes query preprocessing/encoding, dense candidate "
            "retrieval, ColBERT MaxSim reranking, and result construction; excludes "
            "model/client initialization, offline work, warm-up, and answer generation."
        ),
    }
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Mean online efficiency: {report['mean_online_efficiency_ms']} ms")
    print(f"Report saved to: {args.report_out.resolve()}")


if __name__ == "__main__":
    main()
