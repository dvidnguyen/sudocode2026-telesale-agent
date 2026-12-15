"""PostgreSQL storage for explicitly authorized synthetic C.5 data."""
from __future__ import annotations

import os
import re
from contextlib import asynccontextmanager

from psycopg import sql
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

_SCHEMA = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")

DDL = """
CREATE TABLE IF NOT EXISTS gaps (
 id TEXT PRIMARY KEY, scenario_ref TEXT NOT NULL, session_ref TEXT NOT NULL,
 question TEXT NOT NULL, category TEXT, rationale TEXT, reviewer TEXT,
 answer TEXT, source TEXT, approved INTEGER NOT NULL DEFAULT 0
);
ALTER TABLE gaps ADD COLUMN IF NOT EXISTS topic TEXT;
CREATE TABLE IF NOT EXISTS c5_calls (
 call_ref TEXT PRIMARY KEY, source TEXT NOT NULL, execution_id TEXT NOT NULL,
 config TEXT NOT NULL, scenario TEXT NOT NULL, call TEXT NOT NULL, session TEXT NOT NULL,
 run_id TEXT NOT NULL, revision INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT,
 started_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS c5_revisions (
 call_ref TEXT NOT NULL REFERENCES c5_calls(call_ref) ON DELETE CASCADE,
 revision INTEGER NOT NULL, status TEXT NOT NULL, reason TEXT, consolidate_status TEXT,
 extraction_source TEXT, message_fingerprint TEXT,
 updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 PRIMARY KEY(call_ref,revision)
);
CREATE TABLE IF NOT EXISTS c5_candidates (
 id TEXT PRIMARY KEY REFERENCES gaps(id), call_ref TEXT NOT NULL,
 revision INTEGER NOT NULL, question_status TEXT NOT NULL, question_missing_reason TEXT,
 FOREIGN KEY(call_ref,revision) REFERENCES c5_revisions(call_ref,revision),
 UNIQUE(call_ref,revision,id)
);
CREATE TABLE IF NOT EXISTS c5_occurrences (
 candidate_id TEXT NOT NULL REFERENCES c5_candidates(id) ON DELETE CASCADE,
 source_id TEXT NOT NULL, source_type TEXT NOT NULL, turn INTEGER, question_status TEXT NOT NULL,
 answer_turn INTEGER, evidence TEXT, PRIMARY KEY(candidate_id,source_id)
);
CREATE TABLE IF NOT EXISTS c5_answer_observations (
 observation_id TEXT PRIMARY KEY, case_id TEXT NOT NULL REFERENCES gaps(id) ON DELETE CASCADE,
 observation_sha256 TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS c5_retired_ids (
 id TEXT PRIMARY KEY
);
"""


def _schema(name: str) -> str:
    if not _SCHEMA.fullmatch(name) or not (name == "c5" or name.startswith("c5_")):
        raise ValueError("C5 schema must be named c5 or start with c5_")
    return name

class Store:
    """A C5-only pool; never changes memory schemas or grants."""
    def __init__(self, uri: str | None = None, *, schema: str | None = None, synthetic_authorized: bool = False):
        if synthetic_authorized is not True:
            raise PermissionError("C5 requires explicit authorization for synthetic data")
        self.uri = uri or os.environ.get("HARNESS_POSTGRES_URI")
        if not self.uri:
            raise ValueError("HARNESS_POSTGRES_URI is required")
        self.schema = _schema(schema or os.environ.get("C5_POSTGRES_SCHEMA", "c5"))
        from config.cloud import pool_options
        self.pool = AsyncConnectionPool(self.uri, open=False, **pool_options(self.uri, 10),
            kwargs={"autocommit": True, "row_factory": dict_row})

    async def open(self, *, initialize: bool = False) -> None:
        try:
            await self.pool.open(wait=True)
            async with self.pool.connection() as conn:
                foreign = await (await conn.execute(
                    "SELECT c.relname FROM pg_catalog.pg_class c "
                    "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace "
                    "WHERE n.nspname=%s AND c.relkind IN ('r','p','v','m','f','S') "
                    "AND NOT (c.relname = ANY(%s)) LIMIT 1",
                    (self.schema, ["gaps", "c5_calls", "c5_revisions", "c5_candidates",
                                   "c5_occurrences", "c5_answer_observations", "c5_retired_ids"]))).fetchone()
                if foreign:
                    raise ValueError("C5 schema contains non-C5 relations; use a dedicated schema")
                if initialize:
                    async with conn.transaction():
                        await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("c5-schema:" + self.schema,))
                        await conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(self.schema)))
                        await conn.execute(sql.SQL("SET LOCAL search_path TO {}, pg_catalog").format(sql.Identifier(self.schema)))
                        await conn.execute(DDL, prepare=False)
        except BaseException:
            await self.pool.close()
            raise

    async def close(self) -> None:
        await self.pool.close()

    @asynccontextmanager
    async def connection(self):
        async with self.pool.connection() as conn:
            await conn.execute(sql.SQL("SET search_path TO {}, pg_catalog").format(sql.Identifier(self.schema)))
            yield conn


async def mutation_lock(conn, schema: str) -> None:
    """Allow ordinary writers together while excluding import and purge."""
    await conn.execute("SELECT pg_advisory_xact_lock_shared(hashtextextended(%s,0))", ("c5-mutation:" + schema,))


async def lock_gap_id(conn, case_id: str) -> None:
    await conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", ("c5-gap:" + case_id,))
