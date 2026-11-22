"""`CustomerStore` and `CallbackStore` on a throwaway Postgres schema (skips when unreachable)."""

from __future__ import annotations

import json
import uuid
from datetime import date, datetime

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.backoffice.callbacks import CallbackStore
from core.backoffice.customers import CustomerStore, fact_view, mask_phone
from core.btc.state import DDL as BTC_DDL
from core.memory.db import SCHEMA, open_pool

CRM = {"C001": {"customer_id": "C001", "name": "Hoa", "honorific": "chị", "phone": "0984726714", "region": "bac",
                "orders": [{"order_id": "OD1", "status": "delivered"}], "zalo_id": "z1", "fb_id": None},
       "C002": {"customer_id": "C002", "name": "Nam", "honorific": "anh", "phone": "0912345678", "region": "nam", "orders": []}}
ON = date(2026, 11, 21)


def test_mask_phone_and_ttl_flag():
    assert mask_phone("0984726714") == "0984***714" and mask_phone(None) is None and mask_phone("123") is None
    row = {"key": "address", "value": "[ADDRESS_1]", "observed_at": date(2026, 4, 1), "source_session_id": "s1"}
    assert fact_view(row, ON)["stale"] is True  # 234 days > 180
    assert fact_view({**row, "observed_at": date(2026, 11, 1)}, ON)["stale"] is False
    assert fact_view({**row, "key": "honorific"}, ON)["stale"] is False  # no TTL: kept until corrected


@pytest.fixture
async def pool():
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in uri else "?"
    try:
        async with open_pool(uri=f"{uri}{sep}options=-csearch_path%3D{schema}") as p:
            async with p.connection() as conn:
                await conn.execute(SCHEMA, prepare=False)
                await conn.execute(BTC_DDL)
            yield p
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


async def test_customer_list_and_detail(pool):
    async with pool.connection() as conn:
        await conn.execute("INSERT INTO episodes (session_id, customer_id, channel, call_date, summary, outcome) VALUES "
                           "('s1','C001','hotline','2026-04-01','tư vấn','hen_goi_lai'),"
                           "('s2','C001','zalo_oa','2026-11-01','chốt','chot_don'),('s3','N-9','hotline','2026-11-02',NULL,NULL)")
        await conn.execute("INSERT INTO profile_facts (id, customer_id, key, value, observed_at, source_session_id) VALUES "
                           "('f1','C001','address','[ADDRESS_1]','2026-04-01','s1'),"
                           "('f2','C001','size','M','2026-11-01','s2'),('f3','C001','size','L','2026-10-01','s1')")
        await conn.execute("UPDATE profile_facts SET superseded_by = 'f2' WHERE id = 'f3'")
        await conn.execute("INSERT INTO new_customers (phone, customer_id, first_seen) VALUES ('0330176000','N-9','2026-11-02')")
        await conn.execute("INSERT INTO forgotten (customer_id, requested_on) VALUES ('C002','2026-11-10')")
    store = CustomerStore(pool, CRM)

    items = {c["customer_id"]: c for c in await store.list(on=ON)}
    assert set(items) == {"C001", "C002", "N-9"}
    assert items["C001"]["n_calls"] == 2 and items["C001"]["last_outcome"] == "chot_don" and items["C001"]["last_call"] == "2026-11-01"
    assert items["C001"]["n_facts"] == 2 and items["C001"]["n_stale"] == 1  # the April address passed its 180 days
    assert items["N-9"]["source"] == "new" and items["N-9"]["phone"] == "0330***000" and items["C002"]["forgotten"] is True
    assert [c["customer_id"] for c in await store.list(q="hoa", on=ON)] == ["C001"]
    assert "0984726714" not in json.dumps(items)  # phones are shown masked

    d = await store.detail("C001", on=ON)
    assert {f["key"]: f["stale"] for f in d["facts"]} == {"address": True, "size": False}
    assert [s["value"] for s in d["superseded"]] == ["L"] and len(d["episodes"]) == 2
    assert d["channels"] == {"zalo": True, "facebook": False} and d["orders"][0]["order_id"] == "OD1"
    assert (await store.detail("C002", on=ON))["forgotten_on"] == "2026-11-10"
    assert await store.detail("nobody", on=ON) is None
    # a caller the CRM does not know: still openable from the list (J084 / new customers)
    new = await store.detail("N-9", on=ON)
    assert new["phone"] == "0330***000" and new["facts"] == [] and new["episodes"][0]["session_id"] == "s3"


async def test_callback_queue(pool):
    async with pool.connection() as conn:
        for seq, cb in enumerate([
                {"callback_id": "CB0001", "customer_phone": "0984726714", "callback_at": "2026-11-22T10:00", "moved_from": None, "note": "hỏi chồng"},
                {"callback_id": "CB0002", "customer_phone": "0999999999", "callback_at": "2026-11-20T08:00", "moved_from": "2026-11-20T22:00", "note": None}], 1):
            await conn.execute("INSERT INTO btc_state (kind, seq, data) VALUES ('callback', %s, %s)", (seq, json.dumps(cb)))
        await conn.execute("INSERT INTO new_customers (phone, customer_id, first_seen) VALUES ('0999999999','N-9','2026-11-20')")
    store = CallbackStore(pool, CRM)
    now = datetime(2026, 11, 21, 9, 0)

    rows = await store.list(now=now)
    assert [r["callback_id"] for r in rows] == ["CB0002", "CB0001"]  # by time
    assert [r["status"] for r in rows] == ["overdue", "upcoming"]
    assert rows[1]["name"] == "Hoa" and rows[1]["customer_id"] == "C001" and rows[0]["customer_id"] == "N-9"
    assert rows[0]["moved_from"] == "2026-11-20T22:00" and rows[0]["calendar"] is None
    assert "0984726714" not in json.dumps(rows) and rows[1]["phone"] == "0984***714"
    assert [r["callback_id"] for r in await store.list(now=now, status="upcoming")] == ["CB0001"]
    assert [r["callback_id"] for r in await store.list(now=now, day=date(2026, 11, 20))] == ["CB0002"]
    assert rows[0]["customer_id"] == "N-9" and rows[0]["name"] is None  # a registered new caller, no CRM record
