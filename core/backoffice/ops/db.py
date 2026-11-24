"""Tables of the operations metrics, same Postgres as memory (`HARNESS_POSTGRES_URI`)."""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

SCHEMA = """
-- One row per call served by the gateway (any caller, also new or unconfirmed ones).
CREATE TABLE IF NOT EXISTS ops_calls (
    session_id TEXT PRIMARY KEY,
    channel TEXT NOT NULL,                     -- hotline | chat_fanpage | zalo_oa | web_chat | other
    customer_id TEXT,                          -- CRM id; NULL = not identified (no phone is stored)
    customer_status TEXT,
    has_brief BOOLEAN NOT NULL DEFAULT false,
    model TEXT,
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ended_at TIMESTAMPTZ,
    n_turns INT NOT NULL DEFAULT 0,
    outcome TEXT,                              -- end_call outcome, else settled by tools; NULL = open / unknown
    handoff BOOLEAN NOT NULL DEFAULT false,
    handoff_reason TEXT,
    usage JSONB NOT NULL DEFAULT '{}'::jsonb,  -- core.observability.usage per role, running total
    cost_usd NUMERIC,                          -- NULL when a role that ran has no price
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_ops_calls_started ON ops_calls (started_at);

-- One row per customer turn.
CREATE TABLE IF NOT EXISTS ops_turns (
    session_id TEXT NOT NULL REFERENCES ops_calls (session_id) ON DELETE CASCADE,
    turn INT NOT NULL,
    at TIMESTAMPTZ NOT NULL DEFAULT now(),
    ttft_ms INT,                               -- first sentence heard, incl. the harness "let me check"
    ttft_content_ms INT,                       -- first sentence with content (after tools)
    total_ms INT,
    route TEXT,
    tools TEXT[] NOT NULL DEFAULT '{}',
    fallback TEXT,                             -- fixed reply used: llm_error | turn_error | guard kind ...
    guard_actions TEXT[] NOT NULL DEFAULT '{}', -- regenerate | fallback | flag, one per guard event
    guard_kinds TEXT[] NOT NULL DEFAULT '{}',
    PRIMARY KEY (session_id, turn)
);
ALTER TABLE ops_turns ADD COLUMN IF NOT EXISTS ttft_content_ms INT;  -- tables made before 2026-11-18
"""


async def init_ops_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        await conn.execute(SCHEMA, prepare=False)
