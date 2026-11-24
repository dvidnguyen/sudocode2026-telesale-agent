"""Real Postgres, one throwaway schema per test (same approach as core/memory/tests). Skips when unreachable."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.backoffice.auth.config import AuthConfig
from core.backoffice.auth.db import init_auth_schema
from core.backoffice.auth.service import AuthService
from core.memory.db import open_pool

SECRET = "test-secret-" + "x" * 32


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
        await init_auth_schema(p)
        yield p


class FakeClock:
    """Pinned, movable time so tests can expire tokens without sleeping."""

    def __init__(self):
        self.now = datetime(2026, 11, 15, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **kwargs) -> None:
        self.now += timedelta(**kwargs)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def config():
    return AuthConfig(jwt_secret=SECRET, access_ttl=timedelta(minutes=30), refresh_ttl=timedelta(days=7))


@pytest.fixture
async def auth(pool, config, clock):
    service = AuthService(pool, config, clock)
    await service.create_user("an", "an@example.com", "matkhau123", display_name="Nguyễn Văn An")
    return service
