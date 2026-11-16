from __future__ import annotations

import time
import uuid

import psycopg
import pytest

from core.memory.config import FACT_TTL_DAYS, MemoryConfig
from core.memory.db import _uuid7_fallback, init_schema, new_id, open_pool


def test_config_reads_env_each_time(monkeypatch):
    monkeypatch.setenv("HARNESS_POSTGRES_URI", "postgresql://u:p@h:5432/x")
    monkeypatch.setenv("HARNESS_POSTGRES_POOL_SIZE", "3")
    cfg = MemoryConfig()
    assert (cfg.postgres_uri, cfg.pool_size) == ("postgresql://u:p@h:5432/x", 3)
    monkeypatch.delenv("HARNESS_POSTGRES_URI")
    monkeypatch.delenv("HARNESS_POSTGRES_POOL_SIZE")
    assert (MemoryConfig().postgres_uri, MemoryConfig().pool_size) == ("", 10)


def test_open_pool_without_uri_fails(monkeypatch):
    monkeypatch.delenv("HARNESS_POSTGRES_URI", raising=False)
    with pytest.raises(RuntimeError, match="HARNESS_POSTGRES_URI"):
        open_pool()


def test_config_ttl_is_a_copy():
    cfg = MemoryConfig()
    cfg.ttl_days["address"] = 1
    assert FACT_TTL_DAYS["address"] == 180
    assert cfg.is_allowed_key("budget_vnd")
    assert not cfg.is_allowed_key("price_quoted_vnd")


async def fetch(pool, sql, params=()):
    async with pool.connection() as conn:
        return await (await conn.execute(sql, params)).fetchall()


async def execute(pool, sql, params=()):
    async with pool.connection() as conn:
        await conn.execute(sql, params)


async def test_init_schema_creates_all_tables_and_is_idempotent(pool):
    await init_schema(pool)
    rows = await fetch(pool, "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
    assert {"profile_facts", "episodes", "episode_events"} <= {
        r["tablename"] for r in rows
    }


async def test_ids_are_uuid_and_required(pool):
    fact_id = new_id()
    assert uuid.UUID(fact_id).version == 7
    sql = ("INSERT INTO profile_facts (id, customer_id, key, value, observed_at) "
           "VALUES (%s, 'C001', 'address', 'Q.7', '2026-10-15')")
    await execute(pool, sql, (fact_id,))
    with pytest.raises(psycopg.errors.NotNullViolation):
        await execute(pool, sql, (None,))


def test_ids_increase_in_insert_order():
    ids = [new_id() for _ in range(1000)]
    assert ids == sorted(ids)


def test_uuid7_fallback_is_monotonic_within_a_millisecond():
    ids = [_uuid7_fallback() for _ in range(5000)]  # many per ms: the counter orders them, then rolls to the next ms
    assert ids == sorted(ids, key=lambda u: u.int) and len(set(ids)) == len(ids)
    assert [str(u) for u in ids] == sorted(str(u) for u in ids)  # ORDER BY id on the text form keeps insert order
    assert all(u.version == 7 and u.variant == uuid.RFC_4122 for u in ids)


def test_uuid7_fallback_for_python_before_3_14():
    first = _uuid7_fallback()
    time.sleep(0.002)
    second = _uuid7_fallback()
    assert first.version == 7 and first.variant == uuid.RFC_4122
    assert str(first) < str(second)
    if hasattr(uuid, "uuid7"):  # same bit layout as stdlib: first 48 bits are ms
        assert abs((uuid.uuid7().int >> 80) - (second.int >> 80)) < 1000


async def test_episode_open_then_events_then_delete_cascades(pool):
    await execute(pool, "INSERT INTO episodes (session_id, customer_id, channel, call_date) "
                        "VALUES ('S001', 'C001', 'hotline', '2026-10-15')")  # summary still NULL
    event = ("INSERT INTO episode_events (id, session_id, customer_id, channel, call_date, turn, type, payload, source) "
             "VALUES (%s, %s, 'C001', 'hotline', '2026-10-15', 3, 'price_quoted', %s, 'tool')")
    await execute(pool, event, (new_id(), "S001", '{"sku": "SKU-AP-X", "price_vnd": 4290000}'))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):  # event must belong to an opened call
        await execute(pool, event, (new_id(), "S999", "{}"))
    await execute(pool, "DELETE FROM episodes WHERE customer_id = 'C001'")  # customer data deletion
    assert (await fetch(pool, "SELECT COUNT(*) AS n FROM episode_events"))[0]["n"] == 0
