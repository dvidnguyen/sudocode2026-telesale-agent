"""Auth tables, same Postgres as memory (`HARNESS_POSTGRES_URI`). Ids are UUIDv7 strings like the memory tables."""

from __future__ import annotations

from psycopg_pool import AsyncConnectionPool

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,                       -- UUIDv7
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    password_hash TEXT NOT NULL,               -- scrypt, hex
    salt TEXT NOT NULL,                        -- per-user random salt, hex
    phone TEXT,
    role TEXT NOT NULL CHECK (role IN ('staff', 'supervisor')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    avatar TEXT,                               -- image URL
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per login (device). The refresh token itself is never stored, only its SHA-256.
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,                       -- UUIDv7, also the `sid` claim of the access token
    user_id TEXT NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    refresh_token_hash TEXT NOT NULL UNIQUE,
    previous_refresh_hash TEXT,                -- hash before the last rotation; seeing it again = token reuse
    access_exp_at TIMESTAMPTZ NOT NULL,
    refresh_exp_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    user_agent TEXT,
    ip TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_previous ON sessions (previous_refresh_hash);
"""


async def init_auth_schema(pool: AsyncConnectionPool) -> None:
    """Create tables if missing. Safe to call repeatedly."""
    async with pool.connection() as conn:
        await conn.execute(SCHEMA, prepare=False)
