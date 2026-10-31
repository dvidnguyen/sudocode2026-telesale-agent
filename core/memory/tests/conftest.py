"""Async `pool` fixture: real Postgres, one throwaway schema per test.

Tests skip when `HARNESS_POSTGRES_URI` is unset or Postgres is unreachable.
"""

from __future__ import annotations

import uuid

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.memory.db import init_schema, open_pool


@pytest.fixture
async def pool():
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
        async with open_pool(uri=f"{uri}{sep}options=-csearch_path%3D{schema}") as p:
            await init_schema(p)
            yield p
    finally:
        await admin.execute(f"DROP SCHEMA {schema} CASCADE")
        await admin.close()
