from __future__ import annotations

import sqlite3
import time
import uuid

import pytest

from core.memory.config import FACT_TTL_DAYS, MemoryConfig
from core.memory.db import _uuid7_fallback, connect, new_id


def test_config_reads_env_each_time(monkeypatch):
    monkeypatch.setenv("MEMORY_DB_PATH", "/tmp/x.db")
    assert str(MemoryConfig().db_path) == "/tmp/x.db"
    monkeypatch.delenv("MEMORY_DB_PATH")
    assert str(MemoryConfig().db_path) == "data/memory.db"


def test_config_ttl_is_a_copy():
    cfg = MemoryConfig()
    cfg.ttl_days["address"] = 1
    assert FACT_TTL_DAYS["address"] == 180
    assert cfg.is_allowed_key("budget_vnd")
    assert not cfg.is_allowed_key("price_quoted_vnd")


def test_connect_creates_all_tables():
    conn = connect(":memory:")
    tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"customer_identities", "chat_log", "profile_facts", "episodes"} <= tables


def test_connect_twice_on_same_file(tmp_path):
    db = tmp_path / "sub" / "memory.db"
    connect(db).close()
    conn = connect(db)
    assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_shared_phone_allowed_but_no_duplicate_rows():
    conn = connect(":memory:")
    sql = "INSERT INTO customer_identities (customer_id, kind, value) VALUES (?, ?, ?)"
    conn.execute(sql, ("C001", "phone", "0900000000"))
    conn.execute(sql, ("C002", "phone", "0900000000"))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, ("C001", "phone", "0900000000"))


def test_ids_are_uuid_and_required():
    conn = connect(":memory:")
    fact_id = new_id()
    assert uuid.UUID(fact_id).version == 7
    sql = "INSERT INTO profile_facts (id, customer_id, key, value, observed_at) VALUES (?, 'C001', 'address', 'Q.7', '2026-10-15')"
    conn.execute(sql, (fact_id,))
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(sql, (None,))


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
