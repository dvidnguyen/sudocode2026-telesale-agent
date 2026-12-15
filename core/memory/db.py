"""Long-term memory schema and connection pool (Postgres, shared with the LangGraph checkpointer).

Dates are DATE columns holding the call date (`on`); `plain()` returns them as YYYY-MM-DD strings.
Ids are UUIDv7 strings (`new_id()`). customer_id / session_id are BTC codes (C001, S001...).
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
import uuid
from datetime import date

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.memory.config import MemoryConfig
from config.cloud import pool_options

SCHEMA = """
-- Profile: durable facts about the customer. New value = new row, old row points superseded_by to it.
CREATE TABLE IF NOT EXISTS profile_facts (
    id TEXT PRIMARY KEY,           -- UUIDv7
    customer_id TEXT NOT NULL,
    key TEXT NOT NULL,             -- only keys in MemoryConfig.ttl_days; TTL looked up from config on read
    value TEXT NOT NULL,           -- PII masked
    observed_at DATE NOT NULL,
    source_session_id TEXT,
    source TEXT,                   -- 'turn' | 'llm' | 'seed': who wrote the fact
    source_turn INTEGER,           -- turn the customer said it (NULL: end-of-call extraction / seed)
    superseded_by TEXT REFERENCES profile_facts (id) ON DELETE SET NULL
);
ALTER TABLE profile_facts ADD COLUMN IF NOT EXISTS source TEXT;
ALTER TABLE profile_facts ADD COLUMN IF NOT EXISTS source_turn INTEGER;
CREATE INDEX IF NOT EXISTS idx_facts_customer ON profile_facts (customer_id, key);

-- Episodic: one row per call, written at call end by consolidate.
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

-- What happened during a call, append-only; written at call end (tool results + LLM extraction).
CREATE TABLE IF NOT EXISTS episode_events (
    id TEXT PRIMARY KEY,           -- UUIDv7
    session_id TEXT NOT NULL REFERENCES episodes (session_id) ON DELETE CASCADE,
    customer_id TEXT,
    channel TEXT NOT NULL,
    call_date DATE NOT NULL,
    turn INTEGER,
    type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    source TEXT NOT NULL,          -- 'tool' | 'llm' | 'rule'
    ref_event_id TEXT REFERENCES episode_events (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_events_customer ON episode_events (customer_id, type);
CREATE INDEX IF NOT EXISTS idx_events_session ON episode_events (session_id, turn);

-- Data deletion requests (QT-06): profile and episodes are deleted; this row stays so CRM seed history
-- from before `requested_on` is not loaded again (the customer is treated as new).
CREATE TABLE IF NOT EXISTS forgotten (
    customer_id TEXT PRIMARY KEY,
    requested_on DATE NOT NULL
);

-- Callers not in the CRM: the phone they called from → the provisional id their memory is kept under, so the
-- next call from that phone loads it (a phone shared by several CRM customers never gets here).
CREATE TABLE IF NOT EXISTS new_customers (
    phone TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    first_seen DATE NOT NULL
);
"""


_uuid7_lock = threading.Lock()
_uuid7_last = [0, 0]  # [unix ms, 12-bit counter] of the last id this process made


def _uuid7_fallback() -> uuid.UUID:
    """UUIDv7 per RFC 9562 for Python < 3.14: 48-bit Unix ms, 12-bit counter in rand_a (method 1), 62 random bits.
    Monotonic within the process like 3.14's `uuid.uuid7`: same ms → counter + 1 (random start with the top bit clear,
    so 2048+ ids fit in one ms); counter full or clock gone back → the next ms."""
    with _uuid7_lock:
        ms = time.time_ns() // 1_000_000
        if ms > _uuid7_last[0]:
            _uuid7_last[:] = [ms, int.from_bytes(os.urandom(2), "big") & 0x7FF]
        elif _uuid7_last[1] < 0xFFF:
            _uuid7_last[1] += 1
        else:
            _uuid7_last[:] = [_uuid7_last[0] + 1, 0]
        ms, counter = _uuid7_last
    value = ms << 80 | 0x7 << 76 | counter << 64 | 0x2 << 62 | int.from_bytes(os.urandom(8), "big") >> 2
    return uuid.UUID(int=value)


def new_id() -> str:
    """UUIDv7: time prefix, so ORDER BY id = insert order."""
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
        **pool_options(uri, config.pool_size),
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )


async def init_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        # Multi-statement execute needs prepare=False.
        await conn.execute(SCHEMA, prepare=False)
