"""Synthetic-only agent-answer regression with explicit human adjudication.

The automated check observes the production agent and its retrieved documents. It
cannot decide whether a natural-language answer is correct or properly grounded.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import uuid
from datetime import date
from pathlib import Path

from core.backoffice.improve.knowledge_gap import lock_case, person, _text
from core.backoffice.improve.store import mutation_lock
from core.knowledge.sparse_colbert.impl.ingest import parse_markdown


async def load_case(conn, root: Path, case_id: str) -> dict:
    """Require an unchanged, currently reviewable published case and source."""
    row = await lock_case(conn, case_id)
    if not row["approved"] or row["category"] != "knowledge_gap":
        raise ValueError("A reviewed knowledge gap is required")
    case_path = root / "eval" / "testsets" / "knowledge_regression" / (case_id + ".json")
    doc_path = root / "knowledge" / "approved" / (case_id + ".md")
    case = json.loads(case_path.read_text(encoding="utf-8"))
    expected_id = "TEAMGAP-" + case_id
    if case != {"case_id": case_id, "question": row["question"], "expected_chunk_id": expected_id}:
        raise ValueError("Published regression does not match reviewed case")
    chunks, _, _ = parse_markdown(doc_path)
    if (len(chunks) != 1 or chunks[0]["chunk_id"] != expected_id
            or chunks[0]["text"] != row["answer"]
            or chunks[0]["source_note"] != "Nguồn: " + row["source"]):
        raise ValueError("Published document does not match reviewed case")
    return {"case_id": case_id, "question": row["question"], "expected_chunk_id": expected_id,
            "approved_answer": row["answer"], "approved_source": row["source"],
            "approved_reviewer": row["reviewer"], "approval_rationale": row["rationale"],
            "document_sha256": hashlib.sha256(doc_path.read_bytes()).hexdigest()}


async def production_turn(question: str) -> dict:
    """Run one fresh call through CallAgent and its configured sparse retriever."""
    from langgraph.checkpoint.memory import InMemorySaver
    from app import CallAgent
    from core.knowledge.retriever import QdrantRetriever
    from core.llm.factory import model_label
    from core.memory.connect import MemoryDB

    retriever = QdrantRetriever.named("sparse_colbert")
    # Match the production runner: model loading and warm-up must not consume
    # the per-query timeout and silently turn the first retrieval into no docs.
    await asyncio.to_thread(retriever.warm_up)
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None),
                      memory_enabled=False, retriever=retriever)
    session = "c5reg-" + uuid.uuid4().hex
    on = date.today().isoformat()
    try:
        await agent.start_call(session, {}, on)
        answer = "".join([chunk async for chunk in agent.respond_stream(session, question)])
        await agent.end_call(session)
        state = (await agent.graph.aget_state(agent._config(session))).values
        messages = state.get("messages") or []
        last = messages[-1] if messages else None
        return {"answer": answer, "docs": state.get("docs") or [],
                "fallback": (getattr(last, "response_metadata", {}) or {}).get("fallback"),
                "model": model_label(), "call_date": on}
    finally:
        agent.close()


async def run_case(store, root: Path, case_id: str, *, turn=production_turn) -> dict:
    async with store.connection() as conn, conn.transaction():
        await mutation_lock(conn, store.schema)
        case = await load_case(conn, root, case_id)
    observed = await turn(case["question"])
    answer = observed["answer"]
    if not isinstance(answer, str):
        raise ValueError("Invalid agent answer")
    # Prevent known PII patterns entering the result. This is not anonymization.
    from core.agent.pii import hide
    answer = hide(answer)
    docs = observed["docs"]
    matching = [d for d in docs if d.get("chunk_id") == case["expected_chunk_id"]]
    checks = {"answer_nonempty": bool(answer.strip()), "no_fallback": not bool(observed.get("fallback")),
              "approved_chunk_retrieved": any(d.get("text") == case["approved_answer"] for d in matching)}
    return {"schema_version": 1, "observation_id": uuid.uuid4().hex, **case,
            "model": observed["model"], "call_date": observed.get("call_date"), "backend": "sparse_colbert",
            "answer": answer, "retrieved_chunk_ids": [d.get("chunk_id", "") for d in docs],
            "checks": checks, "status": "pending_human_review" if all(checks.values()) else "observable_failure"}


def observation_hash(result: dict) -> str:
    return hashlib.sha256(json.dumps(result, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


async def record_observation(store, root: Path, result: dict, path: Path) -> None:
    """Bind the immutable observation hash to the trusted ledger."""
    created = False
    try:
        async with store.connection() as conn, conn.transaction():
            await mutation_lock(conn, store.schema)
            if any(result.get(k) != v for k, v in (await load_case(conn, root, result["case_id"])).items()):
                raise ValueError("Case changed during observation")
            await conn.execute("INSERT INTO c5_answer_observations VALUES (%s,%s,%s)",
                               (result["observation_id"], result["case_id"], observation_hash(result)))
            write_new(path, result)
            created = True
    except BaseException:
        if created:
            path.unlink()
        raise


async def adjudicate(conn, root: Path, result: dict, reviewer: str, rationale: str, verdict: str) -> dict:
    if result.get("schema_version") != 1 or result.get("status") not in ("pending_human_review", "observable_failure"):
        raise ValueError("Invalid regression observation")
    checks = result.get("checks")
    keys = {"answer_nonempty", "no_fallback", "approved_chunk_retrieved"}
    if not isinstance(checks, dict) or checks.keys() != keys or any(type(v) is not bool for v in checks.values()):
        raise ValueError("Invalid observable checks")
    if checks["answer_nonempty"] != bool(result.get("answer", "").strip()):
        raise ValueError("Inconsistent answer check")
    expected_status = "pending_human_review" if all(checks.values()) else "observable_failure"
    if result["status"] != expected_status:
        raise ValueError("Inconsistent observation status")
    case = await load_case(conn, root, result["case_id"])
    stored = await (await conn.execute("SELECT case_id, observation_sha256 FROM c5_answer_observations WHERE observation_id=%s",
                                       (result.get("observation_id"),))).fetchone()
    digest = observation_hash(result)
    if stored is None or stored["case_id"] != result.get("case_id") or stored["observation_sha256"] != digest:
        raise ValueError("Observation is not bound to this ledger")
    if any(result.get(k) != v for k, v in case.items()):
        raise ValueError("Case changed since observation")
    if verdict not in ("pass", "fail") or (verdict == "pass" and not all(checks.values())):
        raise ValueError("A failed observable check cannot be passed")
    return {"schema_version": 1, "observation_sha256": digest,
            "case_id": result["case_id"], "reviewer": person(reviewer), "rationale": _text(rationale), "verdict": verdict}


def write_new(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-authorized", action="store_true", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("--id", required=True)
    run.add_argument("--out", type=Path, required=True)
    review = sub.add_parser("review")
    review.add_argument("--observation", type=Path, required=True)
    review.add_argument("--reviewer", required=True)
    review.add_argument("--rationale", required=True)
    review.add_argument("--verdict", choices=("pass", "fail"), required=True)
    review.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    from config.env import load_env_file
    from core.backoffice.improve.store import Store
    load_env_file()
    async def execute():
        store = Store(synthetic_authorized=args.synthetic_authorized)
        await store.open()
        try:
            if args.command == "run":
                result = await run_case(store, Path.cwd(), args.id)
                await record_observation(store, Path.cwd(), result, args.out)
                print(result["status"])
                return 0 if result["status"] == "pending_human_review" else 1
            result = json.loads(args.observation.read_text(encoding="utf-8"))
            async with store.connection() as conn, conn.transaction():
                await mutation_lock(conn, store.schema)
                decision = await adjudicate(conn, Path.cwd(), result, args.reviewer, args.rationale, args.verdict)
                write_new(args.out, decision)
            print(decision["verdict"])
            return 0 if decision["verdict"] == "pass" else 1
        finally:
            await store.close()
    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
            return runner.run(execute())
    except Exception:
        print("Agent regression operation failed; check approval, artifacts and runtime.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
