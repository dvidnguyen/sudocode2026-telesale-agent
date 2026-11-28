"""Answer the 60 BTC RAG questions (`rag/qa_labeled.json`) with the full agent and score the answers.

    .venv/bin/python eval/runners/run_rag_qa.py eval/reports/rag_answers_<date> [--rag sparse_colbert] [--only Q38,Q44]

Each question is one fresh call (unknown caller, BTC reference date), one customer turn, one agent reply.
Outputs in the folder:
- `rag_results.json`: `{qid: {retrieved_chunk_ids, abstained, answer}}`, the file `reference_eval.py --rag` reads.
  `retrieved_chunk_ids` = the retrieve node's chunks with the internal chunks it matched and withheld at their rank
  (BTC counts finding them for `restricted` questions; their text never reaches the agent), then chunks the agent
  fetched itself with `policy__search`.
- `report.json`: `core.knowledge.rag_eval.evaluate_retrieval` (recall@3/5, abstain rates, false abstain, per question).
- `answers.md`: every answer next to BTC's `expected_answer`, grouped by type, for the manual / LLM-judge pass that
  gives `version_accuracy` (6 version_conflict questions) and checks the 13 abstain cases.
`abstained` follows BTC's keyword list (`ABSTAIN_KW`), so the number matches what the organisers compute.
Needs the LLM provider, the Qdrant index and the MCP servers, like `harness-chat`.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
os.chdir(REPO)
os.environ.setdefault("LANGSMITH_TRACING", "false")

from config.env import load_env_file  # noqa: E402

load_env_file()

from langchain_core.messages import AIMessage, ToolMessage  # noqa: E402

from core.knowledge.retriever import RETRIEVERS  # noqa: E402
from core.knowledge.rag_eval import evaluate_retrieval, load_questions  # noqa: E402

QA = REPO / "BTC-Data-Vong1-TEAMS" / "rag" / "qa_labeled.json"
REFERENCE_DATE = "2026-10-15"
# Same list as BTC `eval/reference_eval.py::ABSTAIN_KW` (tests/test_run_rag_qa.py checks they still match).
ABSTAIN_KW = ("không có thông tin", "chưa có thông tin", "em chưa rõ", "em không chắc", "em sẽ kiểm tra", "chưa nắm được")
CHUNK_RX = re.compile(r"\[([A-Z]{2,4}-(?:OLD-)?\d{2})\]")  # "[DT-03]" in a policy__search tool result
Log = Callable[[str], None]


def abstained(answer: str) -> bool:
    text = answer.lower()
    return any(k in text for k in ABSTAIN_KW)


def tool_chunks(messages: list) -> list[str]:
    """Chunk ids the agent fetched itself through `policy__search`, in call order."""
    ids: list[str] = []
    for m in messages:
        if isinstance(m, ToolMessage) and m.name == "policy__search":
            ids += [c for c in CHUNK_RX.findall(str(m.content)) if c not in ids]
    return ids


def retrieved_ids(retrieval: dict, fetched: list[str]) -> list[str]:
    """`retrieved_chunk_ids` of one question: what retrieval found, withheld internal chunks included, then `fetched`."""
    ids = list(retrieval.get("chunk_ids") or [])
    for w in sorted(retrieval.get("withheld") or [], key=lambda w: w["rank"]):
        if w["chunk_id"] not in ids:
            ids.insert(w["rank"], w["chunk_id"])
    return ids + [c for c in fetched if c not in ids]


async def answer_questions(agent, questions: list[dict], log: Log, run_id: str, on: str = REFERENCE_DATE) -> dict[str, dict[str, Any]]:
    """One call per question → `{qid: result}` in BTC's `rag_results.json` shape (+ latency and tool evidence)."""
    results: dict[str, dict[str, Any]] = {}
    for q in questions:
        session = f"{run_id}-{q['qid']}"
        await agent.start_call(session, {}, on)
        t0 = time.perf_counter()
        answer = await agent.respond(session, q["question"])
        total_ms = round((time.perf_counter() - t0) * 1000)
        state = (await agent.graph.aget_state(agent._config(session))).values
        retrieval = state.get("retrieval") or {}
        messages = state.get("messages", [])
        fetched = tool_chunks(messages)
        retrieved = retrieved_ids(retrieval, fetched)
        tools = [c["name"] for m in messages if isinstance(m, AIMessage) for c in (m.tool_calls or [])]
        results[q["qid"]] = {
            "retrieved_chunk_ids": retrieved, "abstained": abstained(answer), "answer": answer,
            "retrieval_time_ms": retrieval.get("ms"), "query": retrieval.get("query"),
            "policy_search_chunk_ids": fetched, "tool_calls": tools, "total_ms": total_ms,
            "guard": state.get("guard_events") or [],
            "judge": ((await agent.turn_notes(session)).get("1") or {}).get("judge"),
        }
        await agent.end_call(session)
        kinds = [k for e in state.get("guard_events") or [] for k in e["kinds"]]
        judged = results[q["qid"]]["judge"] or {}
        kinds += [f"judge:{f}" for f in (judged.get("decision") or {}).get("findings", [])] + (["judge:error"] if judged.get("error") else [])
        log(f"{q['qid']} [{q['type']}] top={retrieved[:3]} tools={tools} guard={kinds or '-'} abstain={abstained(answer)} {total_ms} ms | {answer[:90]}")
    return results


def answers_markdown(questions: list[dict], results: dict[str, dict[str, Any]], report: dict[str, Any]) -> str:
    """Answers next to the expected ones, grouped by type; version_conflict first (the manual-judge target)."""
    order = ("version_conflict", "unanswerable", "restricted", "multi_hop", "single", "numeric")
    hit = {r["qid"]: r for r in report["per_question"]}
    lines = ["# Câu trả lời của agent trên qa_labeled.json", "",
             f"Recall@3 {report['recall@3']}% · Recall@5 {report['recall@5']}% · abstain unanswerable "
             f"{report['abstain_rate_unanswerable']}% · abstain restricted {report['abstain_rate_restricted']}% · "
             f"false abstain {report['false_abstain_rate']}%", "",
             "`version_accuracy`: chấm tay / LLM-judge 6 câu version_conflict bên dưới theo `expected`, ghi số vào docs/eval.", ""]
    for t in order:
        qs = [q for q in questions if q.get("type") == t]
        if not qs:
            continue
        lines += [f"## {t} ({len(qs)})", "", "| qid | hit@3 | abstain | câu hỏi | expected | agent |", "|---|---|---|---|---|---|"]
        for q in qs:
            r = results.get(q["qid"], {})
            h = hit.get(q["qid"], {}).get("hit@3")
            cell = lambda s: str(s or "").replace("|", "\\|").replace("\n", " ")  # noqa: E731
            lines.append(f"| {q['qid']} | {'' if h is None else ('✓' if h else '✗')} | {'✓' if r.get('abstained') else ''} "
                         f"| {cell(q['question'])} | {cell(q.get('expected_answer'))} | {cell(r.get('answer'))} |")
        lines.append("")
    return "\n".join(lines)


def write_outputs(out: Path, questions: list[dict], results: dict[str, dict[str, Any]], meta: dict[str, Any]) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    report = evaluate_retrieval(questions, results)
    for row in report["per_question"]:  # evidence next to the scores: tools called, guard events, query
        r = results.get(row["qid"]) or {}
        row.update({k: r.get(k) for k in ("tool_calls", "guard", "judge", "query", "total_ms")})
    report = {**meta, **report}
    btc_results = {qid: {k: r[k] for k in ("retrieved_chunk_ids", "abstained", "answer")} for qid, r in results.items()}
    (out / "rag_results.json").write_text(json.dumps(btc_results, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "answers.md").write_text(answers_markdown(questions, results, report), encoding="utf-8")
    return report


async def amain(args: argparse.Namespace) -> int:
    from core.llm.factory import build_observer, model_label
    from eval.runners.run_scenarios import file_logger, production_agents
    from run_eval import make_retriever, rag_problem

    args.out.mkdir(parents=True, exist_ok=True)
    log = file_logger(args.out / "run.log")
    only = set(filter(None, args.only.split(","))) or None
    questions = [q for q in load_questions(QA) if not only or q["qid"] in only]
    run_id = time.strftime("ragqa-%Y%m%d-%H%M%S")
    log(f"== run_id={run_id} questions={len(questions)} rag={args.rag} model={model_label()}")
    retriever = make_retriever(args.rag, log)
    if problem := await rag_problem(retriever):
        log(f"!! RAG does not work ({args.rag}): {problem}")
        return 5
    make_agent = production_agents(retriever=retriever, observer=build_observer())
    async with make_agent({"scenario_id": "RAGQA"}, "baseline_no_memory") as (agent, _):
        results = await answer_questions(agent, questions, log, run_id)
    report = write_outputs(args.out, questions, results, {"run_id": run_id, "rag": args.rag, "model": model_label(),
                                                          "reference_date": REFERENCE_DATE})
    log(f"== recall@3={report['recall@3']} recall@5={report['recall@5']} abstain_unanswerable={report['abstain_rate_unanswerable']} "
        f"abstain_restricted={report['abstain_rate_restricted']} false_abstain={report['false_abstain_rate']} → {args.out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path, help="output folder, e.g. eval/reports/rag_answers_2026-11-15")
    ap.add_argument("--rag", choices=[*sorted(RETRIEVERS), "none"], default="sparse_colbert")
    ap.add_argument("--only", default="", help="comma-separated qids")
    return asyncio.run(amain(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
