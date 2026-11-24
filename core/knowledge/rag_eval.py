"""Shared scoring for the policy-RAG evaluators (`core/rag_*/impl/evaluate.py`, `experiments/rag/*`).

Mirrors BTC `reference_eval.py::rag_eval` (recall@3/5, multi-hop full recall, recall@5 by type, abstain
rates) and adds per-question evidence. Each evaluator adds its own `retrieval_config` to the report.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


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
            "retrieval_time_ms": result.get("retrieval_time_ms"),
            "retrieval_stages": result.get("retrieval_stages"),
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
    for question_type in ("single", "multi_hop", "version_conflict", "numeric", "unanswerable", "restricted"):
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
