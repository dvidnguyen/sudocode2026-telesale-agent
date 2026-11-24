"""Counts of the offline review queues shown as tickets on the Dashboard (read-only, no text leaves here).

- QA tickets (`gateway/qa_tickets.py`, Postgres `qa_tickets`): by status and trigger source; without the store, the raw
  C.5 issue file (`core/backoffice/improve/feedback/issues.py`, JSON lines).
- Knowledge gaps (`core/backoffice/improve/store.py`, Postgres schema `c5`, table `gaps`): proposed vs approved; without the store, the
  legacy SQLite file.
A missing source means an empty queue; an unreadable one is reported as `error`, never raised.
"""

from __future__ import annotations

import json
import sqlite3
from collections import Counter
from pathlib import Path

from core.backoffice.improve.feedback.issues import ISSUES_FILE

ROOT = Path(__file__).resolve().parents[3]
GAPS_DB = ROOT / "knowledge" / "gaps.sqlite"  # legacy store, before `core/backoffice/improve/migrate_sqlite.py`


def c5_counts(path: Path | None = None) -> dict:
    """{"total", "by_status", "by_source"} of the C.5 issue file."""
    path = path or ISSUES_FILE
    if not path.exists():
        return {"total": 0, "by_status": {}, "by_source": {}}
    status, source, total = Counter(), Counter(), 0
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            issue = json.loads(line)
            total += 1
            status[str(issue.get("status") or "open")] += 1
            source[str(issue.get("source") or "khac")] += 1
    except (OSError, ValueError) as exc:
        return {"total": total, "by_status": dict(status), "by_source": dict(source), "error": type(exc).__name__}
    return {"total": total, "by_status": dict(status), "by_source": dict(source)}


def gap_counts(path: Path | None = None) -> dict:
    """{"total", "approved", "pending", "by_category"} of the knowledge-gap database."""
    path = path or GAPS_DB
    if not path.exists():
        return {"total": 0, "approved": 0, "pending": 0, "by_category": {}}
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
            rows = db.execute("SELECT category, approved FROM gaps").fetchall()
    except sqlite3.Error as exc:
        return {"total": 0, "approved": 0, "pending": 0, "by_category": {}, "error": type(exc).__name__}
    approved = sum(1 for _, a in rows if a)
    return {"total": len(rows), "approved": approved, "pending": len(rows) - approved,
            "by_category": dict(Counter(c or "chua_phan_loai" for c, _ in rows))}


async def qa_counts(pool) -> dict:
    """`c5_counts` shape over the Postgres `qa_tickets` table (`QaTicketStore.pool`)."""
    try:
        async with pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT status, trigger_source, count(*) AS n FROM qa_tickets GROUP BY 1, 2")).fetchall()
    except Exception as exc:
        return {"total": 0, "by_status": {}, "by_source": {}, "error": type(exc).__name__}
    status, source = Counter(), Counter()
    for r in rows:
        r = r if isinstance(r, dict) else dict(zip(("status", "trigger_source", "n"), r))
        status[str(r["status"] or "open")] += r["n"]
        source[str(r["trigger_source"] or "khac")] += r["n"]
    return {"total": sum(status.values()), "by_status": dict(status), "by_source": dict(source)}


async def gap_counts_pg(store) -> dict:
    """`gap_counts` shape over the C.5 store (`core.backoffice.improve.store.Store`)."""
    try:
        async with store.connection() as conn:
            rows = await (await conn.execute("SELECT category, approved FROM gaps")).fetchall()
    except Exception as exc:
        return {"total": 0, "approved": 0, "pending": 0, "by_category": {}, "error": type(exc).__name__}
    pairs = [(r["category"], r["approved"]) if isinstance(r, dict) else tuple(r) for r in rows]
    approved = sum(1 for _, a in pairs if a)
    return {"total": len(pairs), "approved": approved, "pending": len(pairs) - approved,
            "by_category": dict(Counter(c or "chua_phan_loai" for c, _ in pairs))}
