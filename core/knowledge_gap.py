"""Human-reviewed knowledge gaps and retrieval regression cases (no LLM calls)."""
from __future__ import annotations

import argparse
import asyncio
import json
import re
import sqlite3
import sys
from pathlib import Path

from core.loop.pii import hide

ID = re.compile(r"^[A-Za-z0-9]{1,32}$")
REF = re.compile(r"^[a-f0-9]{64}$")
CATEGORIES = ("knowledge_gap", "retrieval", "tool", "unclear", "handoff")


def _text(value: str) -> str:
    value = value.strip()
    if not value or hide(value) != value or re.search(r"(?m)^\s*##\s", value):
        raise ValueError("Text must be nonempty, redacted and contain no chunk headers")
    return value


def _id(value: str) -> str:
    if not ID.fullmatch(value):
        raise ValueError("ID must be alphanumeric (1–32 characters)")
    return value


def _db(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS gaps (
        id TEXT PRIMARY KEY, scenario_ref TEXT NOT NULL, session_ref TEXT NOT NULL,
        question TEXT NOT NULL, category TEXT, rationale TEXT, reviewer TEXT,
        answer TEXT, source TEXT, approved INTEGER NOT NULL DEFAULT 0
    )""")
    return db


def propose(db: sqlite3.Connection, artifact: dict, case_id: str, session_ref: str, question: str) -> None:
    _id(case_id)
    calls = artifact.get("calls") if isinstance(artifact, dict) else None
    if not REF.fullmatch(session_ref) or not isinstance(calls, list):
        raise ValueError("Invalid feedback artifact or session reference")
    matches = [c for c in calls if isinstance(c, dict) and c.get("session_ref") == session_ref]
    if len(matches) != 1 or not isinstance(matches[0].get("scenario_ref"), str) or not REF.fullmatch(matches[0]["scenario_ref"]):
        raise ValueError("Session reference must match exactly one feedback call")
    with db:
        db.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (?, ?, ?, ?)",
                   (case_id, matches[0]["scenario_ref"], session_ref, _text(question)))


def review(db: sqlite3.Connection, case_id: str, category: str, rationale: str, reviewer: str,
           answer: str | None = None, source: str | None = None) -> None:
    _id(case_id)
    if category not in CATEGORIES:
        raise ValueError("Invalid category")
    if category == "knowledge_gap":
        answer, source = _text(answer or ""), _text(source or "")
    elif answer is not None or source is not None:
        raise ValueError("Only knowledge gaps can have approved answers")
    with db:
        row = db.execute("SELECT approved FROM gaps WHERE id = ?", (case_id,)).fetchone()
        if row is None or row["approved"]:
            raise ValueError("Case missing or already reviewed")
        db.execute("UPDATE gaps SET category=?, rationale=?, reviewer=?, answer=?, source=?, approved=1 WHERE id=?",
                   (category, _text(rationale), _text(reviewer), answer, source, case_id))


def publish(db: sqlite3.Connection, case_id: str, root: Path) -> tuple[Path, Path]:
    _id(case_id)
    row = db.execute("SELECT * FROM gaps WHERE id=?", (case_id,)).fetchone()
    if row is None or not row["approved"] or row["category"] != "knowledge_gap":
        raise ValueError("A reviewed knowledge gap is required")
    approved = root / "knowledge" / "approved"
    cases = root / "eval" / "testsets" / "knowledge_regression"
    approved.mkdir(parents=True, exist_ok=True)
    cases.mkdir(parents=True, exist_ok=True)
    chunk_id = "TEAMGAP-" + case_id
    doc = approved / (case_id + ".md")
    case = cases / (case_id + ".json")
    content = f"Nguồn: {row['source']}\n\n## [{chunk_id}] Câu hỏi đã duyệt\n{row['answer']}\n"
    record = {"case_id": case_id, "question": row["question"], "expected_chunk_id": chunk_id}
    # Exclusive creation prevents silent changes to approved content or regression cases.
    with case.open("x", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        with doc.open("x", encoding="utf-8") as f:
            f.write(content)
    except Exception:
        case.unlink()
        raise
    return doc, case


async def check_regressions(cases: Path) -> bool:
    from core.loop.knowledge import QdrantRetriever

    files = sorted(cases.glob("*.json"))
    if not files:
        raise ValueError("No regression cases found")
    retriever = QdrantRetriever.named("sparse_colbert")
    ok = True
    for path in files:
        case = json.loads(path.read_text(encoding="utf-8"))
        docs = await retriever.search(case["question"])
        passed = any(doc["chunk_id"] == case["expected_chunk_id"] for doc in docs)
        print(f"{path.name}: {'PASS' if passed else 'FAIL'}")
        ok &= passed
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("knowledge/gaps.sqlite"))
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("propose")
    p.add_argument("--feedback", type=Path, required=True)
    p.add_argument("--id", required=True)
    p.add_argument("--session-ref", required=True)
    p.add_argument("--question", required=True)
    p.add_argument("--redacted-and-authorized", action="store_true", required=True)
    p = sub.add_parser("review")
    p.add_argument("--id", required=True)
    p.add_argument("--category", choices=CATEGORIES, required=True)
    p.add_argument("--rationale", required=True)
    p.add_argument("--reviewer", required=True)
    p.add_argument("--answer")
    p.add_argument("--source")
    p.add_argument("--redacted-and-authorized", action="store_true", required=True)
    p = sub.add_parser("publish")
    p.add_argument("--id", required=True)
    sub.add_parser("check")
    args = parser.parse_args()
    try:
        if args.command == "check":
            return 0 if asyncio.run(check_regressions(Path("eval/testsets/knowledge_regression"))) else 1
        args.db.parent.mkdir(parents=True, exist_ok=True)
        with _db(args.db) as db:
            if args.command == "propose":
                propose(db, json.loads(args.feedback.read_text(encoding="utf-8")), args.id, args.session_ref, args.question)
            elif args.command == "review":
                review(db, args.id, args.category, args.rationale, args.reviewer, args.answer, args.source)
            else:
                publish(db, args.id, Path.cwd())
        print("OK")
        return 0
    except (ValueError, OSError, sqlite3.Error, KeyError):
        print("Knowledge gap operation failed; check input, approval and file state.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
