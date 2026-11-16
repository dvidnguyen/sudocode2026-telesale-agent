"""Table of the knowledge base metadata, same Postgres as memory."""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

STATUSES = ("hieu_luc", "het_hieu_luc", "noi_bo", "an")  # in force | superseded | internal (never shown) | hidden

SCHEMA = """
-- One row per policy chunk the maintainers have touched or the seed derived; chunks without a row are "hieu_luc".
CREATE TABLE IF NOT EXISTS kb_chunk_meta (
    chunk_id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'hieu_luc' CHECK (status IN ('hieu_luc', 'het_hieu_luc', 'noi_bo', 'an')),
    effective_from DATE,
    effective_to DATE,
    rewrite_text TEXT,                         -- shown to the agent instead of the chunk text (internal numbers)
    note TEXT,
    source TEXT NOT NULL DEFAULT 'seed' CHECK (source IN ('seed', 'manual')),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_by TEXT
);
"""


async def init_kb_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        await conn.execute(SCHEMA, prepare=False)
