"""Async `pool` fixture: real Postgres, one throwaway schema per test.

`schema_uri` gives the connection URI pinned to that schema (for code that opens its own pool, e.g. the
`mcp-memory` server); `pool` is an opened pool on it. Tests skip when `HARNESS_POSTGRES_URI` is unset or
Postgres is unreachable.
"""

from __future__ import annotations

import uuid

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.memory.db import init_schema, open_pool


@pytest.fixture
async def schema_uri():
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = await psycopg.AsyncConnection.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    await admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in uri else "?"
    try:
        yield f"{uri}{sep}options=-csearch_path%3D{schema}"
    finally:
        await admin.execute(f"DROP SCHEMA {schema} CASCADE")
        await admin.close()


@pytest.fixture
async def pool(schema_uri):
    async with open_pool(uri=schema_uri) as p:
        await init_schema(p)
        yield p
