"""Human-adjudicated coverage of an authorized synthetic C5 ledger (read-only)."""
from __future__ import annotations

import argparse
import json
import asyncio
import sys
from pathlib import Path


def _keys(value, required):
    if not isinstance(value, dict) or set(value) != set(required):
        raise ValueError("Invalid assessment format")


def _identifier(value):
    # IDs are references, not a channel for conversation text.
    if not isinstance(value, str) or not value or len(value) > 128 or any(
        not (c.isascii() and (c.isalnum() or c in "_.-")) for c in value
    ):
        raise ValueError("Invalid assessment reference")
    return value


def _rate(numerator, denominator):
    return {"numerator": numerator, "denominator": denominator,
            "rate": numerator / denominator if denominator else None}


async def assess(store, annotation: dict, *, synthetic_authorized: bool = False) -> dict:
    """Compare explicit human event/candidate links to a consistent ledger snapshot.

    The caller asserts that all data are authorized synthetic data. This function
    cannot verify that assertion or whether the named person actually reviewed it.
    """
    if synthetic_authorized is not True:
        raise PermissionError("Synthetic authorization required")
    _keys(annotation, ("schema_version", "annotator", "calls"))
    if type(annotation["schema_version"]) is not int or annotation["schema_version"] != 1:
        raise ValueError("Unsupported assessment version")
    annotator = _identifier(annotation["annotator"])
    calls = annotation["calls"]
    if not isinstance(calls, list):
        raise ValueError("Invalid assessment calls")

    statuses = {name: 0 for name in ("pending", "processing", "completed", "failed", "insufficient_data", "restricted")}
    partitions = {name: 0 for name in ("assessable", "partial", "incomplete", "failed", "restricted")}
    results, seen = [], set()
    event_count = matched_events = candidate_count = matched_candidates = negatives = false_raise_calls = 0
    async with store.connection() as db, db.transaction():
        await db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        ledger_call_count = (await (await db.execute("SELECT COUNT(*) AS n FROM c5_calls")).fetchone())["n"]
        for call in calls:
            _keys(call, ("call_ref", "revision", "status", "reason", "extraction_source",
                         "adjudicated", "events", "candidate_ids", "matches"))
            if call["adjudicated"] is not True:
                raise ValueError("Call must be adjudicated")
            ref = _identifier(call["call_ref"])
            revision = call["revision"]
            if ref in seen or type(revision) is not int or revision < 1:
                raise ValueError("Duplicate call or invalid revision")
            seen.add(ref)
            row = await (await db.execute("""SELECT k.revision, k.status, k.reason, r.status AS revision_status,
                                       r.reason AS revision_reason, r.extraction_source
                                FROM c5_calls k JOIN c5_revisions r
                                  ON r.call_ref=k.call_ref AND r.revision=k.revision
                                WHERE k.call_ref=%s""", (ref,))).fetchone()
            if (row is None or row["revision"] != revision or row["status"] != call["status"]
                    or row["reason"] != call["reason"] or row["extraction_source"] != call["extraction_source"]
                    or row["status"] != row["revision_status"] or row["reason"] != row["revision_reason"]
                    or row["status"] not in statuses):
                raise ValueError("Call snapshot does not match current ledger")
            status, source = row["status"], row["extraction_source"]
            statuses[status] += 1
            if status == "completed" and source in ("consolidate", "independent") and row["reason"] is None:
                partition = "assessable"
            elif status == "completed" and source == "consolidate_partial":
                partition = "partial"
            elif status in ("failed", "restricted"):
                partition = status
            else:
                partition = "incomplete"
            partitions[partition] += 1
            candidate_ids = {item["id"] for item in await (await db.execute(
                "SELECT id FROM c5_candidates WHERE call_ref=%s AND revision=%s", (ref, revision))).fetchall()}
            provided_candidates = call["candidate_ids"]
            if not isinstance(provided_candidates, list):
                raise ValueError("Invalid candidate snapshot")
            candidate_snapshot = [_identifier(item) for item in provided_candidates]
            if len(set(candidate_snapshot)) != len(candidate_snapshot) or set(candidate_snapshot) != candidate_ids:
                raise ValueError("Candidate snapshot does not match current ledger")
            events, links = call["events"], call["matches"]
            if not isinstance(events, list) or not isinstance(links, list):
                raise ValueError("Invalid events or matches")
            event_ids = set()
            for event in events:
                _keys(event, ("id",))
                event_id = _identifier(event["id"])
                if event_id in event_ids:
                    raise ValueError("Duplicate event")
                event_ids.add(event_id)
            pairs = set()
            for link in links:
                _keys(link, ("event_id", "candidate_id"))
                pair = (_identifier(link["event_id"]), _identifier(link["candidate_id"]))
                if pair in pairs or pair[0] not in event_ids or pair[1] not in candidate_ids:
                    raise ValueError("Invalid event-candidate match")
                pairs.add(pair)
            covered_events = {event for event, _ in pairs}
            covered_candidates = {candidate for _, candidate in pairs}
            results.append({"call_ref": ref, "revision": revision, "status": status,
                            "reason": row["reason"], "extraction_source": source, "partition": partition,
                            "event_ids": sorted(event_ids),
                            "matches": [{"event_id": e, "candidate_id": c} for e, c in sorted(pairs)],
                            "missed_event_ids": sorted(event_ids - covered_events),
                            "unmatched_candidate_ids": sorted(candidate_ids - covered_candidates)})
            if partition == "assessable":
                event_count += len(event_ids)
                matched_events += len(covered_events)
                candidate_count += len(candidate_ids)
                matched_candidates += len(covered_candidates)
                if not event_ids:
                    negatives += 1
                    false_raise_calls += bool(candidate_ids)
    return {"schema_version": 1, "annotator": annotator, "annotated_call_count": len(calls),
            "ledger_current_call_count": ledger_call_count,
            "unannotated_current_call_count": ledger_call_count - len(calls),
            "status_counts_annotated": statuses, "partition_counts_annotated": partitions,
            "metrics_assessable_only": {
                "event_recall": _rate(matched_events, event_count),
                "missed_events": event_count - matched_events,
                "matched_candidates": matched_candidates,
                "unmatched_candidates": candidate_count - matched_candidates,
                "false_raise_on_negative_calls": _rate(false_raise_calls, negatives),
            }, "calls": results}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotations", type=Path, required=True)
    parser.add_argument("--synthetic-authorized", action="store_true", required=True,
                        help="confirm all inputs contain only authorized synthetic data")
    args = parser.parse_args()
    try:
        with args.annotations.open(encoding="utf-8") as stream:
            annotations = json.load(stream)
        from config.env import load_env_file
        from core.backoffice.improve.store import Store
        load_env_file()
        async def run():
            store = Store(synthetic_authorized=args.synthetic_authorized)
            await store.open()
            try:
                return await assess(store, annotations, synthetic_authorized=args.synthetic_authorized)
            finally:
                await store.close()
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
            report = runner.run(run())
    except Exception:
        print("Could not assess C5 coverage: invalid input or ledger snapshot.", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
