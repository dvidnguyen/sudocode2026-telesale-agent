"""Tables of the model registry, same Postgres as memory (`HARNESS_POSTGRES_URI`)."""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

SCHEMA = """
-- The company's model catalog: what may be used, at what price, switched on or off.
CREATE TABLE IF NOT EXISTS llm_models (
    id TEXT PRIMARY KEY,                       -- UUIDv7
    provider TEXT NOT NULL,                    -- openai | deepseek | vllm | typesafe | local
    model TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('chat', 'judge', 'embedding')),
    tool_call BOOLEAN NOT NULL DEFAULT false,
    price_in NUMERIC,                          -- USD per 1M input tokens, NULL = unknown
    price_out NUMERIC,                         -- USD per 1M output tokens
    enabled BOOLEAN NOT NULL DEFAULT false,
    source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('seed', 'discovered', 'manual')),
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (provider, model)
);

-- Small configuration documents, one row per key (`runtime` = which model each role uses).
CREATE TABLE IF NOT EXISTS app_config (
    key TEXT PRIMARY KEY,
    value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by TEXT
);
"""


async def init_registry_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        await conn.execute(SCHEMA, prepare=False)
