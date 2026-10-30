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
    assert {"customer_identities", "chat_log", "profile_facts", "episodes", "episode_events"} <= {
        r["tablename"] for r in rows
    }


async def test_shared_phone_allowed_but_no_duplicate_rows(pool):
    sql = "INSERT INTO customer_identities (customer_id, kind, value) VALUES (%s, %s, %s)"
    await execute(pool, sql, ("C001", "phone", "0900000000"))
    await execute(pool, sql, ("C002", "phone", "0900000000"))
    with pytest.raises(psycopg.errors.UniqueViolation):
        await execute(pool, sql, ("C001", "phone", "0900000000"))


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


def test_uuid7_fallback_for_python_before_3_14():
    first = _uuid7_fallback()
    time.sleep(0.002)  # bản tự viết chỉ tăng dần giữa các mili giây khác nhau
    second = _uuid7_fallback()
    assert first.version == 7 and first.variant == uuid.RFC_4122
    assert str(first) < str(second)
    if hasattr(uuid, "uuid7"):  # cùng bố cục bit với bản chuẩn: 48 bit đầu là mili giây
        assert abs((uuid.uuid7().int >> 80) - (second.int >> 80)) < 1000


async def test_chat_log_one_row_per_turn_like_btc_trace(pool):
    sql = ("INSERT INTO chat_log (id, session_id, channel, call_date, turn, customer_text, agent_text) "
           "VALUES (%s, 'S001', 'hotline', '2026-10-15', 1, %s, '')")
    await execute(pool, sql, (new_id(), "Alo, chị hỏi máy lọc không khí phòng 25 mét vuông."))
    (row,) = await fetch(pool, "SELECT tool_calls, consolidated FROM chat_log")
    assert (row["tool_calls"], row["consolidated"]) == ([], False)
    with pytest.raises(psycopg.errors.UniqueViolation):  # cùng session, cùng turn → trùng
        await execute(pool, sql, (new_id(), "ghi lại lượt 1"))


async def test_episode_open_then_events_then_delete_cascades(pool):
    await execute(pool, "INSERT INTO episodes (session_id, customer_id, channel, call_date) "
                        "VALUES ('S001', 'C001', 'hotline', '2026-10-15')")  # summary còn NULL
    event = ("INSERT INTO episode_events (id, session_id, customer_id, channel, call_date, turn, type, payload, source) "
             "VALUES (%s, %s, 'C001', 'hotline', '2026-10-15', 3, 'price_quoted', %s, 'tool')")
    await execute(pool, event, (new_id(), "S001", '{"sku": "SKU-AP-X", "price_vnd": 4290000}'))
    with pytest.raises(psycopg.errors.ForeignKeyViolation):  # event phải thuộc một cuộc gọi đã mở
        await execute(pool, event, (new_id(), "S999", "{}"))
    await execute(pool, "DELETE FROM episodes WHERE customer_id = 'C001'")  # khách yêu cầu xoá dữ liệu
    assert (await fetch(pool, "SELECT COUNT(*) AS n FROM episode_events"))[0]["n"] == 0
