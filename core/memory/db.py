"""One SQLite file holds all memory: data/memory.db

Dates are TEXT YYYY-MM-DD, always the call date (`on`), never wall-clock time.
Ids are UUIDv7 (`new_id()`), stored as TEXT since SQLite has no UUID type.
customer_id and session_id keep BTC codes (C001, S001...) to match CRM and scenarios.
"""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from pathlib import Path

SCHEMA = """
-- Channel identity → customer. No UNIQUE(kind, value): two people can share one phone.
CREATE TABLE IF NOT EXISTS customer_identities (
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- 'phone' | 'zalo_id' | 'fb_id'
    value TEXT NOT NULL,
    UNIQUE (kind, value, customer_id)
);

-- Raw chat log, one row per turn (like BTC trace). Written after each turn.
-- Consolidation at end of call reads rows with consolidated = 0.
CREATE TABLE IF NOT EXISTS chat_log (
    id TEXT PRIMARY KEY NOT NULL,  -- UUIDv7
    session_id TEXT NOT NULL,
    customer_id TEXT,              -- NULL until customer is identified
    channel TEXT NOT NULL,         -- 'hotline' | 'zalo_oa' | 'chat_fanpage'
    call_date TEXT NOT NULL,
    turn INTEGER NOT NULL,         -- starts at 1, like BTC trace
    customer_text TEXT NOT NULL,   -- PII masked
    agent_text TEXT NOT NULL,      -- '' if not answered yet
    tool_calls TEXT NOT NULL DEFAULT '[]',  -- JSON [{name, args, result}], internal `_...` fields stripped
    consolidated INTEGER NOT NULL DEFAULT 0,
    UNIQUE (session_id, turn)
);

-- Profile: durable facts about the customer. UPDATE: new value = new row,
-- old row points superseded_by to it, so history is kept.
CREATE TABLE IF NOT EXISTS profile_facts (
    id TEXT PRIMARY KEY NOT NULL,  -- UUIDv7; NOT NULL since SQLite TEXT PRIMARY KEY allows NULL
    customer_id TEXT NOT NULL,
    key TEXT NOT NULL,             -- only keys in MemoryConfig.ttl_days; TTL looked up from config on read
    value TEXT NOT NULL,           -- PII masked
    observed_at TEXT NOT NULL,
    source_session_id TEXT,
    superseded_by TEXT REFERENCES profile_facts (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_customer ON profile_facts (customer_id, key);

-- Episodic: one row per call. Created at call start, summary/outcome filled at call end.
CREATE TABLE IF NOT EXISTS episodes (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    call_date TEXT NOT NULL,
    summary TEXT,                  -- NULL until consolidated
    outcome TEXT
);
CREATE INDEX IF NOT EXISTS idx_episodes_customer ON episodes (customer_id, call_date);

-- What happened during a call, append-only. Tool events written in-turn,
-- LLM events written at call end.
CREATE TABLE IF NOT EXISTS episode_events (
    id TEXT PRIMARY KEY NOT NULL,  -- UUIDv7
    session_id TEXT NOT NULL REFERENCES episodes (session_id) ON DELETE CASCADE,
    customer_id TEXT,
    channel TEXT NOT NULL,
    call_date TEXT NOT NULL,
    turn INTEGER,
    type TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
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


def connect(path: Path | str) -> sqlite3.Connection:
    """Open (or create) the DB and ensure all tables exist. Safe to call repeatedly."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 3000")
    conn.executescript(SCHEMA)
    return conn
