"""Inspect the synthetic-only C5 ledger; review and publish via core.backoffice.improve.knowledge_gap."""
from __future__ import annotations

import argparse
import json
import asyncio
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-authorized", action="store_true", required=True,
                        help="confirm the database contains only authorized synthetic calls")
    parser.add_argument("view", choices=("calls", "candidates"))
    parser.add_argument("--all-revisions", action="store_true",
                        help="include historical candidates (not reviewable)")
    parser.add_argument("--candidate-id", help="show only this candidate")
    args = parser.parse_args()
    if args.view != "candidates" and (args.all_revisions or args.candidate_id):
        parser.error("--all-revisions and --candidate-id require the candidates view")
    sql = {
        "calls": """SELECT k.call_ref, k.source, k.execution_id, k.run_id, k.config, k.scenario, k.call,
                           k.session, k.revision, k.status, k.reason, r.consolidate_status, r.extraction_source
                    FROM c5_calls k JOIN c5_revisions r ON r.call_ref=k.call_ref AND r.revision=k.revision
                    ORDER BY k.started_at, k.call_ref""",
        "candidates": """SELECT c.id, c.call_ref, c.revision, k.revision AS current_revision,
                                k.status AS call_status, k.reason AS call_reason,
                                r.status AS revision_status, r.reason AS revision_reason,
                                r.consolidate_status, r.extraction_source,
                                c.question_status, c.question_missing_reason,
                                CASE WHEN c.question_missing_reason IS NULL THEN g.question ELSE NULL END AS question,
                                g.category, g.reviewer, g.rationale, g.approved
                         FROM c5_candidates c JOIN c5_calls k ON k.call_ref=c.call_ref
                         JOIN c5_revisions r ON r.call_ref=c.call_ref AND r.revision=c.revision
                         JOIN gaps g ON g.id=c.id
                         WHERE (%s OR k.revision=c.revision) AND (%s::text IS NULL OR c.id=%s)
                         ORDER BY c.call_ref, c.revision, c.id""",
    }
    from config.env import load_env_file
    from core.backoffice.improve.store import Store
    load_env_file()
    async def inspect():
        store = Store(synthetic_authorized=args.synthetic_authorized)
        await store.open()
        try:
            async with store.connection() as db, db.transaction():
                await db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                params = (args.all_revisions, args.candidate_id, args.candidate_id) if args.view == "candidates" else ()
                rows = await (await db.execute(sql[args.view], params)).fetchall()
                for item in rows:
                    if args.view == "candidates":
                        item["occurrences"] = await (await db.execute(
                            "SELECT source_type, source_id, turn, question_status, answer_turn, evidence "
                            "FROM c5_occurrences WHERE candidate_id=%s ORDER BY source_id", (item["id"],))).fetchall()
                    print(json.dumps(item, ensure_ascii=False))
        finally:
            await store.close()
    try:
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
            runner.run(inspect())
    except Exception:
        parser.exit(1, "Could not read C5 ledger.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
