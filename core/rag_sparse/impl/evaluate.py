"""Evaluate policy retrieval against BTC's labeled RAG questions.

Run from the repository root:
    python -m core.rag.impl.evaluate --out rag_results.json

The output can be passed directly to BTC's reference_eval.py --rag option.
Metrics follow BTC's reference_eval.py rag_eval formula. If --results-in is
omitted, the script evaluates this project's sparse retriever and records that
it does not abstain or generate an answer. Supply real system outputs to score
the system's abstention behavior.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.rag.config import DEFAULT_TOP_K  # noqa: E402
from core.rag_sparse.impl.retriever import SparseRetriever  # noqa: E402

QA_FILE = PROJECT_ROOT / "BTC-Data-Vong1-TEAMS" / "rag" / "qa_labeled.json"


def load_questions(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        raise ValueError(f"Không có danh sách questions hợp lệ trong {path}")
    return questions


def evaluate_retrieval(
    questions: list[dict[str, Any]],
    results_by_qid: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Mirror BTC reference_eval.py::rag_eval and add per-question evidence."""
    report: dict[str, Any] = {}
    per_question: list[dict[str, Any]] = []
    for question in questions:
        qid = question["qid"]
        result = results_by_qid.get(qid, {})
        relevant = set(question.get("relevant_chunk_ids", []))
        # BTC allows sub-chunk IDs in result files as ID#offset.
        found = [str(chunk_id).split("#")[0] for chunk_id in result.get("retrieved_chunk_ids", [])]
        row: dict[str, Any] = {
            "qid": qid,
            "type": question.get("type"),
            "question": question.get("question"),
            "relevant_chunk_ids": sorted(relevant),
            "retrieved_chunk_ids": found,
            "has_relevant_chunk": bool(relevant),
            "abstained": bool(result.get("abstained", False)),
            "answer": result.get("answer", ""),
            "expected_answer": question.get("expected_answer"),
        }
        for k in (3, 5):
            top_ids = set(found[:k])
            row[f"hit@{k}"] = bool(relevant & top_ids) if relevant else None
            if question.get("type") == "multi_hop":
                row[f"multi_hop_full_recall@{k}"] = relevant <= top_ids if relevant else None
        per_question.append(row)

    for k in (3, 5):
        # Match reference_eval.py exactly: skip questions without relevant IDs
        # and questions absent from the submitted result file.
        eligible = [
            q for q in questions
            if q.get("relevant_chunk_ids") and q["qid"] in results_by_qid
        ]
        hits = 0
        multi_hop_full = 0
        multi_hop_count = 0
        for question in eligible:
            relevant = set(question["relevant_chunk_ids"])
            found = {
                str(chunk_id).split("#")[0]
                for chunk_id in results_by_qid[question["qid"]].get("retrieved_chunk_ids", [])[:k]
            }
            hits += int(bool(relevant & found))
            if question.get("type") == "multi_hop":
                multi_hop_count += 1
                multi_hop_full += int(relevant <= found)

        report[f"recall@{k}"] = round(100 * hits / len(eligible), 1) if eligible else None
        report[f"recall@{k}_hits"] = f"{hits}/{len(eligible)}"
        report[f"multi_hop_full_recall@{k}"] = (
            round(100 * multi_hop_full / multi_hop_count, 1) if multi_hop_count else None
        )
        report[f"multi_hop_full_recall@{k}_hits"] = f"{multi_hop_full}/{multi_hop_count}"

    by_type_recall_at_5: dict[str, float | None] = {}
    # This is the exact subset reported by BTC's reference evaluator.
    for question_type in ("single", "multi_hop", "version_conflict", "numeric"):
        eligible = [
            q for q in questions
            if q.get("type") == question_type
            and q.get("relevant_chunk_ids")
            and q["qid"] in results_by_qid
        ]
        hits = 0
        for question in eligible:
            relevant = set(question["relevant_chunk_ids"])
            found = {
                str(chunk_id).split("#")[0]
                for chunk_id in results_by_qid[question["qid"]].get("retrieved_chunk_ids", [])[:5]
            }
            hits += int(bool(relevant & found))
        by_type_recall_at_5[question_type] = (
            round(100 * hits / len(eligible), 1) if eligible else None
        )
    report["by_type_recall@5"] = by_type_recall_at_5
    for question_type in ("unanswerable", "restricted"):
        subset = [q for q in questions if q.get("type") == question_type]
        abstained = sum(
            bool(results_by_qid.get(q["qid"], {}).get("abstained")) for q in subset
        )
        report[f"abstain_rate_{question_type}"] = (
            round(100 * abstained / len(subset), 1) if subset else None
        )
    abstain_questions = [
        q for q in questions if q.get("type") in ("unanswerable", "restricted")
    ]
    correct_abstentions = sum(
        bool(results_by_qid.get(q["qid"], {}).get("abstained"))
        for q in abstain_questions
    )
    report["abstain_accuracy"] = (
        round(100 * correct_abstentions / len(abstain_questions), 1)
        if abstain_questions else None
    )
    report["abstain_accuracy_cases"] = (
        f"{correct_abstentions}/{len(abstain_questions)}"
    )
    answerable = [
        q for q in questions if q.get("type") not in ("unanswerable", "restricted")
    ]
    false_abstain = sum(
        bool(results_by_qid.get(q["qid"], {}).get("abstained")) for q in answerable
    )
    report["false_abstain_rate"] = (
        round(100 * false_abstain / len(answerable), 1) if answerable else None
    )
    report["version_accuracy"] = None
    report["note"] = (
        "Version accuracy và chất lượng câu trả lời (answer) chấm bằng LLM-judge/tay "
        "theo expected_answer; file này chỉ chấm retrieval + abstain."
    )
    report["n_questions"] = len(questions)
    report["per_question"] = per_question
    return report


def main() -> None:
    # Windows shells may default to cp1252, which cannot print Vietnamese text.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Đánh giá retrieval RAG bằng bộ câu hỏi BTC.")
    parser.add_argument("--qa", type=Path, default=QA_FILE, help="File qa_labeled.json")
    parser.add_argument("--out", type=Path, default=Path("rag_results.json"))
    parser.add_argument(
        "--report-out", type=Path, default=Path("rag_eval_report.json"),
        help="File báo cáo chỉ số và kết quả chi tiết theo từng câu hỏi.",
    )
    parser.add_argument("--top-k", type=int, default=max(DEFAULT_TOP_K, 5))
    parser.add_argument(
        "--results-in", type=Path, default=None,
        help="File kết quả thật của hệ thống dạng qid -> retrieved_chunk_ids/abstained/answer.",
    )
    args = parser.parse_args()
    if args.top_k < 5:
        parser.error("--top-k phải >= 5 để tính Recall@5")

    questions = load_questions(args.qa)
    if args.results_in:
        result_rows = json.loads(args.results_in.read_text(encoding="utf-8"))
        if not isinstance(result_rows, dict):
            parser.error("--results-in phải là JSON object, key là qid.")
        print(f"Đọc output hệ thống từ {args.results_in}")
    else:
        retriever = SparseRetriever()
        result_rows: dict[str, dict[str, Any]] = {}
        for index, question in enumerate(questions, start=1):
            qid = question["qid"]
            retrieved = retriever.retrieve(question["question"], top_k=args.top_k)
            result_rows[qid] = {
                "retrieved_chunk_ids": [item["chunk_id"] for item in retrieved],
                # Current implementation has retrieval only; it has no abstention
                # decision or generated answer to score.
                "abstained": False,
                "answer": "",
            }
            print(f"[{index}/{len(questions)}] {qid}: {len(retrieved)} kết quả")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(result_rows, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    report = evaluate_retrieval(questions, result_rows)
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print("\nKết quả retrieval:")
    summary = {key: value for key, value in report.items() if key != "per_question"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print(f"\nĐã ghi output tương thích reference_eval.py: {args.out.resolve()}")
    print(f"Đã ghi báo cáo đánh giá chi tiết: {args.report_out.resolve()}")
    print(
        "Output có thể truyền bằng --rag vào reference_eval.py; script BTC cũng cần --scenarios và --trace."
    )
    print("Version accuracy và chất lượng answer cần judge/người chấm theo expected_answer.")
    if not args.results_in:
        print("Đây là retriever thuần: abstained=false và answer rỗng; abstain_rate sẽ phản ánh việc chưa có logic từ chối.")


if __name__ == "__main__":
    main()
