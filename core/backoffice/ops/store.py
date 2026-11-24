"""`OpsStore`: call and turn measurements written by the gateway, and the Dashboard aggregates.

Writes take measurements only (channel, CRM id, timings, tool names, guard kinds, token usage); never a phone or
what was said. Percentiles follow BTC `reference_eval.py` (p50 = median, p95 = the same index rule).
"""

from __future__ import annotations

import statistics
from collections import Counter, defaultdict
from datetime import date, timedelta

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from core.memory.config import CHANNELS, OUTCOMES

TZ = "Asia/Ho_Chi_Minh"
OPEN, UNKNOWN = "chua_ket_thuc", "khong_ro"  # outcome buckets besides BTC's OUTCOMES
GUARD_ACTIONS = ("regenerate", "fallback", "flag")


def percentile(xs: list[float], q: float) -> int | None:
    """p50 = median; other q by BTC's index rule (`reference_eval.p95`)."""
    if not xs:
        return None
    if q == 0.5:
        return int(statistics.median(xs))
    s = sorted(xs)
    return int(s[min(len(s) - 1, int(round(q * len(s) + 0.5)) - 1)])


def _stats(xs: list[float]) -> dict:
    return {"n": len(xs), "p50_ms": percentile(xs, 0.5), "p95_ms": percentile(xs, 0.95)}


def _round(x: float | None, nd: int = 6) -> float | None:
    return None if x is None else round(float(x), nd)


class OpsStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    # --- writes (gateway call routes) -------------------------------------------------------------
    async def start(self, session_id: str, *, channel: str, customer_id: str | None, customer_status: str | None,
                    has_brief: bool, model: str | None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO ops_calls (session_id, channel, customer_id, customer_status, has_brief, model)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON CONFLICT (session_id) DO NOTHING""",
                (session_id, channel, customer_id, customer_status, has_brief, model))

    async def turn(self, session_id: str, *, turn: int, ttft_ms: int | None, total_ms: int | None, route: str | None,
                   ttft_content_ms: int | None = None,
                   tools: list[str], fallback: str | None, guard_events: list[dict], customer_id: str | None,
                   customer_status: str | None, has_brief: bool, outcome: str | None, handoff: bool,
                   handoff_reason: str | None, usage: dict, cost_usd: float | None) -> None:
        """One turn row and the call's running totals (outcome / handoff from tools, usage so far)."""
        actions = [str(e.get("action") or "") for e in guard_events]
        kinds = sorted({str(k) for e in guard_events for k in (e.get("kinds") or [])})
        async with self.pool.connection() as conn:
            await conn.execute(
                """INSERT INTO ops_turns (session_id, turn, ttft_ms, ttft_content_ms, total_ms, route, tools, fallback,
                                          guard_actions, guard_kinds)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                   ON CONFLICT (session_id, turn) DO NOTHING""",
                (session_id, turn, ttft_ms, ttft_content_ms, total_ms, route, tools, fallback, actions, kinds))
            await conn.execute(
                """UPDATE ops_calls SET n_turns = GREATEST(n_turns, %s),
                          customer_id = COALESCE(%s, customer_id), customer_status = COALESCE(%s, customer_status),
                          has_brief = has_brief OR %s, outcome = COALESCE(%s, outcome),
                          handoff = handoff OR %s, handoff_reason = COALESCE(%s, handoff_reason),
                          usage = %s, cost_usd = %s, updated_at = now()
                   WHERE session_id = %s""",
                (turn, customer_id, customer_status, has_brief, outcome, handoff, handoff_reason, Jsonb(usage),
                 cost_usd, session_id))

    async def end(self, session_id: str, *, outcome: str | None, handoff: bool, handoff_reason: str | None,
                  usage: dict, cost_usd: float | None) -> None:
        """Close the call with its final outcome and full usage (observer of the last turn + extractor)."""
        async with self.pool.connection() as conn:
            await conn.execute(
                """UPDATE ops_calls SET ended_at = COALESCE(ended_at, now()), outcome = COALESCE(%s, outcome),
                          handoff = handoff OR %s, handoff_reason = COALESCE(%s, handoff_reason),
                          usage = %s, cost_usd = %s, updated_at = now()
                   WHERE session_id = %s""",
                (outcome, handoff, handoff_reason, Jsonb(usage), cost_usd, session_id))

    async def cost_per_call(self) -> tuple[float | None, int]:
        """Mean cost of ended, priced calls (Models page summary) and how many there are."""
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT avg(cost_usd) AS mean, count(*) AS n FROM ops_calls WHERE ended_at IS NOT NULL AND cost_usd IS NOT NULL"
            )).fetchone()
        return _round(row["mean"], 4), int(row["n"])

    # --- reads (dashboard) ------------------------------------------------------------------------
    async def summary(self, days: int = 7, today: date | None = None, handoff_limit: int = 20) -> dict:
        """Everything the Vận hành tab shows for the last `days` days (local dates, Asia/Ho_Chi_Minh)."""
        async with self.pool.connection() as conn:
            if today is None:
                today = (await (await conn.execute(f"SELECT (now() AT TIME ZONE '{TZ}')::date AS d")).fetchone())["d"]
            start = today - timedelta(days=days - 1)
            prev_start, prev_end = start - timedelta(days=days), start - timedelta(days=1)
            previous = await (await conn.execute(
                f"""SELECT ended_at, outcome, handoff, cost_usd FROM ops_calls
                    WHERE (started_at AT TIME ZONE '{TZ}')::date BETWEEN %s AND %s""", (prev_start, prev_end))).fetchall()
            calls = await (await conn.execute(
                f"""SELECT session_id, channel, customer_id, customer_status, (started_at AT TIME ZONE '{TZ}')::date AS day, started_at,
                           ended_at, n_turns, outcome, handoff, handoff_reason, usage, cost_usd
                    FROM ops_calls WHERE (started_at AT TIME ZONE '{TZ}')::date BETWEEN %s AND %s
                    ORDER BY started_at DESC""", (start, today))).fetchall()
            turns = await (await conn.execute(
                f"""SELECT t.ttft_ms, t.ttft_content_ms, t.total_ms, t.fallback, t.guard_actions, t.guard_kinds
                    FROM ops_turns t JOIN ops_calls c USING (session_id)
                    WHERE (c.started_at AT TIME ZONE '{TZ}')::date BETWEEN %s AND %s""", (start, today))).fetchall()
        out = aggregate(calls, turns, start, today, handoff_limit)
        out["previous"] = {"from": prev_start.isoformat(), "to": prev_end.isoformat(), **headline(previous)}
        return out


def headline(calls: list[dict]) -> dict:
    """The tile numbers of a window: calls, close rate (of ended calls), handoffs, mean cost of priced ended calls."""
    ended = [c for c in calls if c["ended_at"] is not None]
    closed = sum(1 for c in ended if c["outcome"] == "chot_don")
    priced = [float(c["cost_usd"]) for c in ended if c["cost_usd"] is not None]
    return {"calls": len(calls), "close_rate": round(100 * closed / len(ended), 1) if ended else None,
            "handoffs": sum(1 for c in calls if c["handoff"]),
            "cost_per_call_usd": _round(statistics.mean(priced), 5) if priced else None}


def turn_kind(t: dict) -> str:
    """How a turn's reply came out: fallback (fixed reply: model error or guard gave up) > regenerated > clean."""
    actions = set(t["guard_actions"] or [])
    if t["fallback"] or "fallback" in actions:
        return "fallback"
    return "regenerated" if "regenerate" in actions else "clean"


def aggregate(calls: list[dict], turns: list[dict], start: date, today: date, handoff_limit: int = 20) -> dict:
    """Dashboard blocks from raw rows (pure: unit-tested without a database)."""
    days = [start + timedelta(days=i) for i in range((today - start).days + 1)]
    by_day = {d: Counter() for d in days}
    channels, outcomes = Counter(), Counter()
    for c in calls:
        ch = c["channel"] if c["channel"] in CHANNELS else "other"
        channels[ch] += 1
        if c["day"] in by_day:
            by_day[c["day"]][ch] += 1
        if c["outcome"] in OUTCOMES:
            outcomes[c["outcome"]] += 1
        else:
            outcomes[OPEN if c["ended_at"] is None else UNKNOWN] += 1
    ended = [c for c in calls if c["ended_at"] is not None]
    closed = sum(1 for c in ended if c["outcome"] == "chot_don")

    priced = [float(c["cost_usd"]) for c in ended if c["cost_usd"] is not None]
    roles: dict[str, dict] = defaultdict(lambda: {"input": 0, "output": 0, "cached": 0, "calls": 0})
    for c in ended:
        for role, u in (c["usage"] or {}).items():
            for k in roles[role]:
                roles[role][k] += int(u.get(k) or 0)

    actions, kinds, fallbacks = Counter(), Counter(), Counter()
    turn_kinds = Counter(turn_kind(t) for t in turns)
    for t in turns:
        actions.update(a for a in t["guard_actions"] or [] if a)
        kinds.update(t["guard_kinds"] or [])
        if t["fallback"]:
            fallbacks[t["fallback"]] += 1

    handoffs = [c for c in calls if c["handoff"]]
    return {
        "window": {"days": len(days), "from": start.isoformat(), "to": today.isoformat()},
        "totals": {
            "calls": len(calls), "ended": len(ended), "open": len(calls) - len(ended), "closed": closed,
            "close_rate": round(100 * closed / len(ended), 1) if ended else None,
            "handoffs": len(handoffs), "identified": sum(1 for c in calls if c.get("customer_status") == "known"),
            "cost_per_call_usd": _round(statistics.mean(priced), 5) if priced else None,
        },
        "by_day": [{"date": d.isoformat(), "total": sum(by_day[d].values()), "channels": dict(by_day[d])} for d in days],
        "by_channel": dict(channels.most_common()),
        "outcomes": dict(outcomes.most_common()),
        "latency": {"ttft": _stats([t["ttft_ms"] for t in turns if t["ttft_ms"] is not None]),
                    "ttft_content": _stats([t["ttft_content_ms"] for t in turns if t.get("ttft_content_ms") is not None]),
                    "total": _stats([t["total_ms"] for t in turns if t["total_ms"] is not None]),
                    "turns": len(turns), "max_total_ms": max((t["total_ms"] for t in turns if t["total_ms"] is not None), default=None)},
        "turn_kinds": {k: turn_kinds.get(k, 0) for k in ("clean", "regenerated", "fallback")},
        "cost": {"per_call_mean_usd": _round(statistics.mean(priced), 5) if priced else None,
                 "per_call_p95_usd": _round(sorted(priced)[min(len(priced) - 1, int(round(0.95 * len(priced) + 0.5)) - 1)], 5)
                 if priced else None,
                 "total_usd": _round(sum(priced), 4) if priced else None,
                 "calls_priced": len(priced), "calls_unpriced": len(ended) - len(priced),
                 "by_role": dict(roles)},
        "handoffs": [{"session_id": c["session_id"], "started_at": c["started_at"].isoformat(), "channel": c["channel"],
                      "customer_id": c["customer_id"] if c.get("customer_status") == "known" else None, "reason": c["handoff_reason"], "ended": c["ended_at"] is not None}
                     for c in handoffs[:handoff_limit]],
        "tickets": {"fallback_turns": sum(fallbacks.values()), "fallback_by_kind": dict(fallbacks.most_common()),
                    "guard": {a: actions.get(a, 0) for a in GUARD_ACTIONS},
                    "guard_kinds": dict(kinds.most_common(8))},
    }
