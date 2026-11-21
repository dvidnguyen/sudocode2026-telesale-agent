"""`aggregate` without a database; `OpsStore` on a throwaway Postgres schema (skips when unreachable)."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

import psycopg
import pytest

from config.env import load_env_file, optional_env
from core.memory.db import open_pool
from core.backoffice.ops import OpsStore, init_ops_schema, percentile
from core.backoffice.ops.store import OPEN, UNKNOWN, aggregate

D1, D2 = date(2026, 11, 17), date(2026, 11, 18)
AT = datetime(2026, 11, 18, 3, 0, tzinfo=timezone.utc)


def _call(sid, day, channel="hotline", outcome=None, ended=True, cost=0.01, handoff=False, usage=None):
    new = sid in ("new", "b")  # "b": new caller with a provisional id, not an identified customer
    return {"session_id": sid, "channel": channel, "customer_id": None if sid == "new" else ("N-1" if new else "C1"),
            "customer_status": "new" if new else "known", "day": day,
            "started_at": AT, "ended_at": AT if ended else None, "n_turns": 3, "outcome": outcome, "handoff": handoff,
            "handoff_reason": "khach_yeu_cau" if handoff else None, "usage": usage or {}, "cost_usd": cost}


def test_percentile_follows_btc_rules():
    assert percentile([], 0.95) is None
    assert percentile([1, 2, 3, 4], 0.5) == 2  # int(median 2.5)
    assert percentile(list(range(1, 21)), 0.95) == 20  # index round(19.5) - 1 = 19
    assert percentile([5], 0.95) == 5


def test_aggregate_counts_days_channels_outcomes_and_cost():
    calls = [
        _call("a", D2, outcome="chot_don", usage={"agent": {"input": 100, "output": 10, "cached": 50, "calls": 2}}),
        _call("b", D2, channel="zalo_oa", outcome="chuyen_may", handoff=True, cost=None),
        _call("c", D1, channel="weird", outcome=None, ended=True, cost=0.03),
        _call("new", D1, outcome=None, ended=False, cost=None),
    ]
    turns = [{"ttft_ms": 100 * i, "total_ms": 1000 * i, "fallback": "llm_error" if i == 1 else None,
              "guard_actions": ["regenerate"] if i == 2 else [], "guard_kinds": ["price"] if i == 2 else []}
             for i in range(1, 5)]
    s = aggregate(calls, turns, D1, D2)
    assert s["window"] == {"days": 2, "from": "2026-11-17", "to": "2026-11-18"}
    assert s["totals"]["calls"] == 4 and s["totals"]["ended"] == 3 and s["totals"]["open"] == 1
    assert s["totals"]["closed"] == 1 and s["totals"]["close_rate"] == 33.3 and s["totals"]["handoffs"] == 1
    assert s["totals"]["identified"] == 2  # the provisional id of new caller "b" does not count
    assert s["by_day"] == [{"date": "2026-11-17", "total": 2, "channels": {"other": 1, "hotline": 1}},
                           {"date": "2026-11-18", "total": 2, "channels": {"hotline": 1, "zalo_oa": 1}}]
    assert s["outcomes"] == {"chot_don": 1, "chuyen_may": 1, UNKNOWN: 1, OPEN: 1}
    assert s["cost"]["calls_priced"] == 2 and s["cost"]["calls_unpriced"] == 1  # the open call is not counted
    assert s["cost"]["per_call_mean_usd"] == 0.02 and s["cost"]["by_role"]["agent"]["cached"] == 50
    assert s["latency"]["ttft"] == {"n": 4, "p50_ms": 250, "p95_ms": 400}
    assert s["tickets"]["fallback_turns"] == 1 and s["tickets"]["guard"] == {"regenerate": 1, "fallback": 0, "flag": 0}
    assert s["handoffs"][0]["session_id"] == "b" and s["handoffs"][0]["reason"] == "khach_yeu_cau"
    assert s["handoffs"][0]["customer_id"] is None  # provisional id hidden
    assert s["latency"]["ttft_content"]["n"] == 0 and s["latency"]["max_total_ms"] == 4000
    assert s["turn_kinds"] == {"clean": 2, "regenerated": 1, "fallback": 1}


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
            await init_ops_schema(p)
            await init_ops_schema(p)  # idempotent
            yield p
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


async def test_store_round_trip(pool):
    store = OpsStore(pool)
    usage = {"agent": {"input": 1000, "output": 20, "cached": 0, "calls": 1}}
    await store.start("s1", channel="hotline", customer_id=None, customer_status="new", has_brief=False, model="openai/x")
    await store.start("s1", channel="hotline", customer_id=None, customer_status="new", has_brief=False, model="openai/x")
    await store.turn("s1", turn=1, ttft_ms=800, ttft_content_ms=1200, total_ms=2000, route="consult", tools=["handoff__transfer"],
                     fallback=None, guard_events=[{"kinds": ["price"], "action": "regenerate"}], customer_id="C9",
                     customer_status="known", has_brief=True, outcome="chuyen_may", handoff=True,
                     handoff_reason="khieu_nai", usage=usage, cost_usd=0.0004)
    await store.end("s1", outcome=None, handoff=False, handoff_reason=None,
                    usage={**usage, "extractor": {"input": 500, "output": 50, "cached": 0, "calls": 1}}, cost_usd=0.0007)
    s = await store.summary(days=7)
    assert s["totals"]["calls"] == 1 and s["totals"]["handoffs"] == 1 and s["outcomes"] == {"chuyen_may": 1}
    assert s["handoffs"][0]["reason"] == "khieu_nai" and s["handoffs"][0]["customer_id"] == "C9"
    assert s["cost"]["by_role"]["extractor"]["output"] == 50 and s["cost"]["per_call_mean_usd"] == 0.0007
    assert s["tickets"]["guard_kinds"] == {"price": 1} and s["latency"]["total"]["p95_ms"] == 2000
    assert s["latency"]["ttft_content"]["p50_ms"] == 1200 and s["totals"]["identified"] == 1
    assert await store.cost_per_call() == (0.0007, 1)
    assert s["previous"]["calls"] == 0 and s["previous"]["close_rate"] is None
