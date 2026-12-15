"""PostgreSQL persistence for web UI calls and turn-level staff feedback in the `public` schema.

Kept separate from schema `c5`, which enforces a strict 7-relation allowlist in `core.backoffice.improve.store.Store`.
Customer phones/identifiers are redacted before saving feedback notes or on QT-06 data deletion.
"""

from __future__ import annotations

import json
from typing import Any

from psycopg_pool import AsyncConnectionPool

from core.agent.pii import hide

SCHEMA = """
CREATE TABLE IF NOT EXISTS ui_calls (
    session_id TEXT PRIMARY KEY,
    identity JSONB NOT NULL DEFAULT '{}'::jsonb,
    call_on TEXT NOT NULL,
    channel TEXT NOT NULL,
    started_at TEXT NOT NULL,
    customer JSONB,
    brief JSONB NOT NULL DEFAULT '{}'::jsonb,
    turns JSONB NOT NULL DEFAULT '[]'::jsonb,
    ended BOOLEAN NOT NULL DEFAULT FALSE,
    result JSONB,
    assignee TEXT,
    model TEXT,
    cost_usd DOUBLE PRECISION,
    c5_summary JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE ui_calls ADD COLUMN IF NOT EXISTS mode TEXT NOT NULL DEFAULT 'auto';

CREATE TABLE IF NOT EXISTS ui_turn_feedback (
    session_id TEXT NOT NULL,
    turn INTEGER NOT NULL,
    vote TEXT NOT NULL CHECK (vote IN ('up', 'down')),
    reason TEXT,
    note TEXT,
    proposed_case_id TEXT,
    voter TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (session_id, turn)
);

CREATE TABLE IF NOT EXISTS qa_tickets (
    id TEXT PRIMARY KEY,
    trigger_source TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    source_kind TEXT NOT NULL,
    run_id TEXT,
    run_dir TEXT,
    scenario TEXT,
    call_name TEXT,
    session_id TEXT,
    turn INTEGER,
    trace_ref TEXT,
    git_revision TEXT,
    playbook_version TEXT,
    catalog_version TEXT,
    customer_text TEXT NOT NULL DEFAULT '',
    draft_agent_text TEXT,
    final_agent_text TEXT NOT NULL DEFAULT '',
    tool_calls JSONB NOT NULL DEFAULT '[]'::jsonb,
    retrieved_docs JSONB NOT NULL DEFAULT '[]'::jsonb,
    guard_notes JSONB NOT NULL DEFAULT '[]'::jsonb,
    customer_heard_wrong BOOLEAN NOT NULL DEFAULT TRUE,
    impact_summary TEXT NOT NULL DEFAULT '',
    repeat_count INTEGER NOT NULL DEFAULT 1,
    suggested_category TEXT NOT NULL DEFAULT 'tool',
    diagnosis_note TEXT NOT NULL DEFAULT '',
    proposed_fix_layer TEXT NOT NULL DEFAULT 'none',
    proposed_fix_note TEXT,
    confirmed_category TEXT,
    fix_layer TEXT,
    target_files JSONB NOT NULL DEFAULT '[]'::jsonb,
    risk_note TEXT,
    regression_test_ref TEXT,
    decision_rationale TEXT,
    reviewer TEXT,
    reviewed_at TIMESTAMPTZ,
    verification_note TEXT,
    verified_golden_set TEXT,
    rollback_ref TEXT,
    linked_gap_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_qa_tickets_status ON qa_tickets (status, severity);
CREATE TABLE IF NOT EXISTS c5_knowledge_tests (
    case_id TEXT PRIMARY KEY,
    result JSONB NOT NULL,
    tested_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS c5_gap_verdicts (
    candidate_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    verdict TEXT NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    source_ref TEXT,
    model TEXT,
    judged_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS tags JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS rule TEXT;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS rules_version INTEGER;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS missing TEXT;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS checked TEXT;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS same_as TEXT;
ALTER TABLE c5_gap_verdicts ADD COLUMN IF NOT EXISTS topic TEXT;
"""


async def init_ui_schema(pool: AsyncConnectionPool) -> None:
    """Create UI gateway tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        await conn.execute(SCHEMA, prepare=False)


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


class UiStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def load_calls(self, limit: int = 200, *, owner: str | None = None, session: str | None = None) -> dict[str, dict]:
        filters = []
        args = []
        if owner is not None:
            filters.append("session_id IN (SELECT session_id FROM agentcore_calls WHERE owner_id=%s)")
            args.append(owner)
        if session is not None:
            filters.append("session_id=%s")
            args.append(session)
        where = " WHERE " + " AND ".join(filters) if filters else ""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT session_id, identity, call_on, channel, started_at, customer, brief, turns, "
                "ended, result, assignee, model, cost_usd, c5_summary, mode "
                "FROM ui_calls" + where + " ORDER BY updated_at DESC LIMIT %s",
                (*args, limit),
            )
            rows = await cur.fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            out[r["session_id"]] = {
                "session_id": r["session_id"],
                "identity": r["identity"] or {},
                "on": r["call_on"],
                "channel": r["channel"],
                "started_at": r["started_at"],
                "customer": r["customer"],
                "brief": r["brief"] or {},
                "turns": r["turns"] or [],
                "ended": bool(r["ended"]),
                "result": r["result"],
                "assignee": r["assignee"],
                "model": r["model"],
                "cost_usd": r["cost_usd"],
                "c5_summary": r["c5_summary"],
                "mode": r["mode"],
            }
        return out

    async def save_call(self, info: dict) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO ui_calls (session_id, identity, call_on, channel, started_at, customer, brief, "
                "turns, ended, result, assignee, model, cost_usd, c5_summary, mode, updated_at) "
                "VALUES (%s, %s::jsonb, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s::jsonb, %s, %s, %s, %s::jsonb, %s, now()) "
                "ON CONFLICT (session_id) DO UPDATE SET "
                "identity=EXCLUDED.identity, call_on=EXCLUDED.call_on, channel=EXCLUDED.channel, "
                "customer=EXCLUDED.customer, brief=EXCLUDED.brief, turns=EXCLUDED.turns, ended=EXCLUDED.ended, "
                "result=EXCLUDED.result, assignee=EXCLUDED.assignee, model=EXCLUDED.model, "
                "cost_usd=EXCLUDED.cost_usd, c5_summary=EXCLUDED.c5_summary, mode=EXCLUDED.mode, updated_at=now()",
                (
                    info["session_id"],
                    _dump(info.get("identity") or {}),
                    info["on"],
                    info.get("channel") or "hotline",
                    info["started_at"],
                    _dump(info["customer"]) if info.get("customer") is not None else None,
                    _dump(info.get("brief") or {}),
                    _dump(info.get("turns") or []),
                    bool(info.get("ended")),
                    _dump(info["result"]) if info.get("result") is not None else None,
                    info.get("assignee"),
                    info.get("model"),
                    info.get("cost_usd"),
                    _dump(info["c5_summary"]) if info.get("c5_summary") is not None else None,
                    info.get("mode") or "auto",
                ),
            )

    async def copilot_blocks(self, since: str) -> list[dict]:
        """`copilot` block of every sent copilot turn from `since` (local ISO date, like the turn's `at`)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT t->'copilot' AS block FROM ui_calls, jsonb_array_elements(turns) AS t "
                "WHERE jsonb_typeof(t->'copilot') = 'object' AND t->>'at' >= %s", (since,))
            return [r["block"] for r in await cur.fetchall()]

    async def scrub_call(self, session_id: str) -> None:
        """Remove personal content on QT-06 data deletion while keeping lifecycle tombstone."""
        summary = {"status": "restricted", "reason": "privacy_request", "candidates": 0, "candidate_ids": []}
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM ui_turn_feedback WHERE session_id=%s", (session_id,))
            await conn.execute("DELETE FROM qa_tickets WHERE session_id=%s", (session_id,))
            await conn.execute("DELETE FROM c5_gap_verdicts WHERE session_id=%s", (session_id,))
            await conn.execute(
                "UPDATE ui_calls SET identity='{}'::jsonb, customer=NULL, brief='{}'::jsonb, "
                "turns='[]'::jsonb, ended=TRUE, c5_summary=%s::jsonb, updated_at=now() WHERE session_id=%s",
                (_dump(summary), session_id),
            )

    async def knowledge_tests(self) -> dict[str, dict]:
        """Last test of each added document (core/backoffice/improve/knowledge_check.py) by case id."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT case_id, result, tested_at FROM c5_knowledge_tests")
            return {r["case_id"]: {**r["result"], "tested_at": r["tested_at"].isoformat(timespec="seconds")}
                    for r in await cur.fetchall()}

    async def save_knowledge_test(self, case_id: str, result: dict) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO c5_knowledge_tests (case_id, result) VALUES (%s, %s::jsonb) ON CONFLICT (case_id) "
                "DO UPDATE SET result=EXCLUDED.result, tested_at=now()", (case_id, _dump(result)))

    async def delete_knowledge_test(self, case_id: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM c5_knowledge_tests WHERE case_id=%s", (case_id,))

    async def gap_verdicts(self) -> dict[str, dict]:
        """C.5 gap judge results (core/backoffice/improve/gap_judge.py) by candidate id."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT candidate_id, verdict, reason, source_ref, model, tags, rule, "
                                     "rules_version, missing, checked, same_as, topic FROM c5_gap_verdicts")
            return {r["candidate_id"]: dict(r) for r in await cur.fetchall()}

    async def save_gap_verdicts(self, session_id: str, verdicts: dict[str, dict], model: str) -> None:
        async with self.pool.connection() as conn:
            for candidate_id, v in verdicts.items():
                await conn.execute(
                    "INSERT INTO c5_gap_verdicts (candidate_id, session_id, verdict, reason, source_ref, model, tags, "
                    "rule, rules_version, missing, checked, same_as, topic) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (candidate_id) DO UPDATE SET verdict=EXCLUDED.verdict, reason=EXCLUDED.reason, "
                    "source_ref=EXCLUDED.source_ref, model=EXCLUDED.model, tags=EXCLUDED.tags, rule=EXCLUDED.rule, "
                    "rules_version=EXCLUDED.rules_version, missing=EXCLUDED.missing, checked=EXCLUDED.checked, "
                    "same_as=EXCLUDED.same_as, topic=EXCLUDED.topic, "
                    "judged_at=now()",
                    (candidate_id, session_id, v["verdict"], v["reason"], v["source_ref"], model,
                     _dump(v.get("tags") or []), v.get("rule"), v.get("rules_version"), v.get("missing"),
                     v.get("checked"), v.get("same_as"), v.get("topic")),
                )

    async def gap_reports(self) -> dict[str, dict]:
        """Questions raised with 👎: case id -> {session, turn}."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT proposed_case_id, session_id, turn FROM ui_turn_feedback WHERE proposed_case_id IS NOT NULL")
            return {r["proposed_case_id"]: {"session": r["session_id"], "turn": r["turn"]}
                    for r in await cur.fetchall()}

    async def split_gap(self, candidate_id: str) -> None:
        """A reviewer says the AI grouped wrongly: unlink this question from every other one."""
        async with self.pool.connection() as conn:
            await conn.execute("UPDATE c5_gap_verdicts SET same_as=NULL WHERE candidate_id=%s OR same_as=%s",
                               (candidate_id, candidate_id))

    async def upsert_feedback(
        self,
        session_id: str,
        turn: int,
        *,
        vote: str,
        reason: str | None = None,
        note: str | None = None,
        proposed_case_id: str | None = None,
        voter: str | None = None,
    ) -> dict:
        clean_note = hide(note.strip())[:500] if note and note.strip() else None
        clean_reason = reason.strip()[:60] if reason and reason.strip() else None
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "INSERT INTO ui_turn_feedback (session_id, turn, vote, reason, note, proposed_case_id, voter, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (session_id, turn) DO UPDATE SET "
                "vote=EXCLUDED.vote, reason=EXCLUDED.reason, note=EXCLUDED.note, "
                "proposed_case_id=COALESCE(EXCLUDED.proposed_case_id, ui_turn_feedback.proposed_case_id), "
                "voter=EXCLUDED.voter, updated_at=now() "
                "RETURNING session_id, turn, vote, reason, note, proposed_case_id, voter, updated_at",
                (session_id, turn, vote, clean_reason, clean_note, proposed_case_id, voter),
            )
            row = await cur.fetchone()
        return {
            "session_id": row["session_id"],
            "turn": row["turn"],
            "vote": row["vote"],
            "reason": row["reason"],
            "note": row["note"],
            "proposed_case_id": row["proposed_case_id"],
            "voter": row["voter"],
            "updated_at": row["updated_at"].isoformat(timespec="seconds") if row.get("updated_at") else None,
        }

    async def session_feedback(self, session_id: str) -> dict[int, dict]:
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT turn, vote, reason, note, proposed_case_id, voter, updated_at "
                "FROM ui_turn_feedback WHERE session_id=%s ORDER BY turn",
                (session_id,),
            )
            rows = await cur.fetchall()
        return {
            int(r["turn"]): {
                "vote": r["vote"],
                "reason": r["reason"],
                "note": r["note"],
                "proposed_case_id": r["proposed_case_id"],
                "voter": r["voter"],
                "updated_at": r["updated_at"].isoformat(timespec="seconds") if r.get("updated_at") else None,
            }
            for r in rows
        }

    async def feedback_summary(self) -> dict:
        async with self.pool.connection() as conn:
            counts = await (
                await conn.execute(
                    "SELECT COUNT(*) FILTER (WHERE vote='up') AS up, "
                    "COUNT(*) FILTER (WHERE vote='down') AS down FROM ui_turn_feedback"
                )
            ).fetchone()
            reasons = await (
                await conn.execute(
                    "SELECT COALESCE(reason, 'khac') AS reason, COUNT(*) AS n "
                    "FROM ui_turn_feedback WHERE vote='down' GROUP BY 1 ORDER BY n DESC"
                )
            ).fetchall()
        up = int((counts or {}).get("up") or 0)
        down = int((counts or {}).get("down") or 0)
        return {
            "up": up,
            "down": down,
            "total": up + down,
            "down_by_reason": {r["reason"]: int(r["n"]) for r in reasons},
        }

    async def all_feedback(self) -> dict[str, dict[int, dict]]:
        async with self.pool.connection() as conn:
            rows = await (
                await conn.execute(
                    "SELECT session_id, turn, vote, reason, note, proposed_case_id, voter, updated_at "
                    "FROM ui_turn_feedback ORDER BY session_id, turn"
                )
            ).fetchall()
        out: dict[str, dict[int, dict]] = {}
        for r in rows:
            out.setdefault(r["session_id"], {})[int(r["turn"])] = {
                "vote": r["vote"],
                "reason": r["reason"],
                "note": r["note"],
                "proposed_case_id": r["proposed_case_id"],
                "voter": r["voter"],
                "updated_at": r["updated_at"].isoformat(timespec="seconds") if r.get("updated_at") else None,
            }
        return out
