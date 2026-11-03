"""Long-term memory schema and connection pool (Postgres, shared with the LangGraph checkpointer).

Dates are DATE columns holding the call date (`on`); `plain()` returns them as YYYY-MM-DD strings.
Ids are UUIDv7 strings (`new_id()`). customer_id / session_id are BTC codes (C001, S001...).
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import date

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.memory.config import MemoryConfig

SCHEMA = """
-- Channel identity → customer. No UNIQUE(kind, value): two people can share one phone.
CREATE TABLE IF NOT EXISTS customer_identities (
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- 'phone' | 'zalo_id' | 'fb_id'
    value TEXT NOT NULL,
    UNIQUE (kind, value, customer_id)
);

-- Raw chat log, one row per turn (like BTC trace). Written after each turn.
-- Consolidation at end of call reads rows with consolidated = false.
CREATE TABLE IF NOT EXISTS chat_log (
    id TEXT PRIMARY KEY,           -- UUIDv7
    session_id TEXT NOT NULL,
    customer_id TEXT,              -- NULL until customer is identified
    channel TEXT NOT NULL,         -- 'hotline' | 'zalo_oa' | 'chat_fanpage'
    call_date DATE NOT NULL,
    turn INTEGER NOT NULL,         -- starts at 1, like BTC trace
    customer_text TEXT NOT NULL,   -- PII masked
    agent_text TEXT NOT NULL,      -- '' if not answered yet
    tool_calls JSONB NOT NULL DEFAULT '[]',  -- [{name, args, result}], internal `_...` fields stripped
    consolidated BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (session_id, turn)
);

-- Profile: durable facts about the customer. New value = new row, old row points superseded_by to it.
CREATE TABLE IF NOT EXISTS profile_facts (
    id TEXT PRIMARY KEY,           -- UUIDv7
    customer_id TEXT NOT NULL,
    key TEXT NOT NULL,             -- only keys in MemoryConfig.ttl_days; TTL looked up from config on read
    value TEXT NOT NULL,           -- PII masked
    observed_at DATE NOT NULL,
    source_session_id TEXT,
    superseded_by TEXT REFERENCES profile_facts (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_customer ON profile_facts (customer_id, key);

-- Episodic: one row per call. Created at call start, summary/outcome filled at call end.
CREATE TABLE IF NOT EXISTS episodes (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    call_date DATE NOT NULL,
    summary TEXT,                  -- NULL until consolidated
    outcome TEXT,
    seq BIGINT GENERATED ALWAYS AS IDENTITY  -- open order; orders calls on the same day
);
CREATE INDEX IF NOT EXISTS idx_episodes_customer ON episodes (customer_id, call_date);

-- What happened during a call, append-only. Tool events written in-turn,
-- LLM events written at call end.
CREATE TABLE IF NOT EXISTS episode_events (
    id TEXT PRIMARY KEY,           -- UUIDv7
    session_id TEXT NOT NULL REFERENCES episodes (session_id) ON DELETE CASCADE,
    customer_id TEXT,
    channel TEXT NOT NULL,
    call_date DATE NOT NULL,
    turn INTEGER,
    type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    source TEXT NOT NULL,          -- 'tool' | 'llm' | 'crm_seed'
    ref_event_id TEXT REFERENCES episode_events (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_events_customer ON episode_events (customer_id, type);
CREATE INDEX IF NOT EXISTS idx_events_session ON episode_events (session_id, turn);
"""


def _uuid7_fallback() -> uuid.UUID:
    """UUIDv7 per RFC 9562 for Python < 3.14: 48-bit Unix ms + 74 random bits.
    Not monotonic within the same ms (3.14's uuid7 has a counter, so it is)."""
    value = (time.time_ns() // 1_000_000) << 80 | int.from_bytes(os.urandom(10), "big")
    value = (value & ~(0xF << 76)) | (0x7 << 76)  # version 7
    value = (value & ~(0x3 << 62)) | (0x2 << 62)  # variant RFC 9562
    return uuid.UUID(int=value)


def new_id() -> str:
    """UUIDv7: time prefix, so ORDER BY id = insert order. Turn order within a call still uses chat_log.turn."""
    return str(uuid.uuid7() if hasattr(uuid, "uuid7") else _uuid7_fallback())


def plain(row: dict) -> dict:
    """Postgres row → dict with DATE values as YYYY-MM-DD strings."""
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in row.items()}


def open_pool(config: MemoryConfig | None = None, uri: str | None = None) -> AsyncConnectionPool:
    """Unopened pool shared by the checkpointer and long-term memory (opened with `async with`).

    Connection kwargs required by the LangGraph checkpointer: autocommit, dict rows, prepare_threshold=0.
    """
    config = config or MemoryConfig()
    uri = uri or config.postgres_uri
    if not uri:
        raise RuntimeError("Missing required env var: HARNESS_POSTGRES_URI")
    return AsyncConnectionPool(
        uri,
        max_size=config.pool_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )


async def init_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        # Multi-statement execute needs prepare=False.
        await conn.execute(SCHEMA, prepare=False)
