"""Callbacks → events on the team Google Calendar (part A). Background, after the call path; never blocks a turn.

Source: the `callback` rows of `btc_state` (`core/btc/state.py`, written by `schedule__callback` in `mcp-catalog`).
Each row becomes one 15-minute event; `callback_sync` records which rows are on the calendar.

- Off unless `GOOGLE_CALENDAR_SYNC=on`. The first pass stores a watermark (`integration_state`): only callbacks
  booked after it are synced, so test callbacks already in the dev database never reach the real calendar.
- A row is keyed by callback id + the time its `btc_state` row was written: BTC numbers callbacks `CB0001…` again
  after a reset, and a new CB0001 must not look synced. The Google event id is derived from that key, so a retry
  after a crash finds the same event instead of creating a second one.
- What leaves for Google: customer id, the last 4 phone digits, the callback id, the time. No name, no full phone,
  no free-text note (the note can carry an address; the mirror has no PII vault to mask it).
- A second booking in the same call (the customer moved the time) moves the first event (`replaces`, given by the
  `schedule__callback` wrapper). Across calls BTC has no notion of "the same callback": each booking is its own event.
- `reset()` deletes the events this mirror created and moves the watermark to now (demo reset; pair it with
  `DELETE FROM btc_state`).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
from datetime import timedelta

from core.integrations.slots import SLOT_MINUTES, local

log = logging.getLogger(__name__)

DDL = """
CREATE TABLE IF NOT EXISTS callback_sync (
  key text PRIMARY KEY,
  callback_id text NOT NULL,
  event_id text NOT NULL,
  callback_at text NOT NULL,
  status text NOT NULL CHECK (status IN ('synced', 'moved', 'error')),
  error text,
  attempts int NOT NULL DEFAULT 1,
  synced_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS integration_state (
  key text PRIMARY KEY,
  value jsonb NOT NULL,
  updated_at timestamptz NOT NULL DEFAULT now());
"""
MAX_ATTEMPTS = 5
WATERMARK = "calendar_sync_from"


def enabled() -> bool:
    return os.environ.get("GOOGLE_CALENDAR_SYNC", "off").strip().lower() in ("1", "on", "true")


def event_id(key: str) -> str:
    """Google event id for a sync key: base32hex lowercase (Google allows a-v and 0-9), stable per key."""
    return base64.b32hexencode(hashlib.sha1(key.encode()).digest()).decode().lower().rstrip("=")


def event_fields(cb: dict, customer_id: str | None) -> dict:
    """Summary / description / start / end of a callback event; only ids and the last 4 phone digits."""
    phone = "".join(ch for ch in str(cb.get("customer_phone") or "") if ch.isdigit())
    tail = f"***{phone[-4:]}" if len(phone) >= 4 else "***"
    who = customer_id or "khách mới"
    start = local(cb["callback_at"])
    end = start + timedelta(minutes=SLOT_MINUTES)
    lines = [f"Mã lịch: {cb['callback_id']}", f"Khách: {who}", f"SĐT: {tail}"]
    if cb.get("moved_from"):
        lines.append(f"Khách hẹn {cb['moved_from']}, dời vào giờ làm việc.")
    lines.append("Tạo tự động từ tổng đài AI.")
    return {"summary": f"Gọi lại {who} · {tail} · {cb['callback_id']}", "description": "\n".join(lines),
            "start": start.strftime("%Y-%m-%dT%H:%M:%S"), "end": end.strftime("%Y-%m-%dT%H:%M:%S")}


def _failed(result) -> str | None:
    if isinstance(result, dict) and result.get("error"):
        return str(result.get("error"))[:300]
    return None


def _exists(error: str | None) -> bool:
    return bool(error) and any(w in error.lower() for w in ("409", "already exists", "duplicate"))


class CallbackMirror:
    """Sync loop body over a psycopg async pool (the gateway's) and a `google.Calendar`."""

    def __init__(self, pool, calendar, crm=None):
        self.pool, self.calendar, self.crm = pool, calendar, crm  # crm: phone → customer_id | None
        self.replaces: dict[str, str] = {}  # new callback id → callback id it moves (same call, `schedule__callback`)
        self.last: dict = {}

    async def init(self) -> None:
        async with self.pool.connection() as conn:
            for statement in filter(str.strip, DDL.split(";")):
                await conn.execute(statement)

    async def _watermark(self, conn):
        row = await (await conn.execute("SELECT value FROM integration_state WHERE key = %s", (WATERMARK,))).fetchone()
        if row:
            return _first(row)
        await conn.execute("INSERT INTO integration_state (key, value) VALUES (%s, to_jsonb(now()::text)) "
                           "ON CONFLICT (key) DO NOTHING", (WATERMARK,))
        row = await (await conn.execute("SELECT value FROM integration_state WHERE key = %s", (WATERMARK,))).fetchone()
        return _first(row)

    async def pending(self) -> list[dict]:
        """Callbacks booked after the watermark that are not on the calendar yet (or failed fewer than 5 times)."""
        async with self.pool.connection() as conn:
            mark = await self._watermark(conn)
            try:
                rows = await (await conn.execute(
                    "SELECT data, created_at FROM btc_state WHERE kind = 'callback' AND created_at >= %s::timestamptz "
                    "ORDER BY seq", (mark,))).fetchall()
            except Exception as exc:  # no btc_state table yet: nothing booked
                if "btc_state" in str(exc):
                    return []
                raise
            done = {_first(r) for r in await (await conn.execute(
                "SELECT key FROM callback_sync WHERE status <> 'error' OR attempts >= %s", (MAX_ATTEMPTS,))).fetchall()}
        out = []
        for row in rows:
            data, created = (row["data"], row["created_at"]) if isinstance(row, dict) else row
            cb = data if isinstance(data, dict) else json.loads(data)
            key = f"{cb['callback_id']}@{created.isoformat()}"
            if key not in done:
                out.append({**cb, "_key": key})
        return out

    async def sync_once(self) -> dict:
        """One pass: create (or move) the event of every pending callback. {"synced", "moved", "errors"}."""
        stats = {"synced": 0, "moved": 0, "errors": 0}
        for cb in await self.pending():
            key = cb.pop("_key")
            customer_id = None
            if self.crm is not None:
                try:
                    customer_id = await asyncio.to_thread(self.crm, cb.get("customer_phone"))
                except Exception:
                    customer_id = None
            fields = event_fields(cb, customer_id)
            old = await self._synced_event(self.replaces.get(cb["callback_id"]))
            try:
                if old:  # same call, new time: move the first event
                    eid = old["event_id"]
                    error = _failed(await self.calendar.move(eid, fields["start"], fields["end"], fields["summary"]))
                    status = "error" if error else "synced"
                    if not error:
                        await self._mark(old["key"], "moved")
                        stats["moved"] += 1
                else:
                    eid = event_id(key)
                    error = _failed(await self.calendar.create(eid, **fields))
                    status = "synced" if (not error or _exists(error)) else "error"
                    stats["synced"] += status == "synced"
            except Exception as exc:  # timeout, server gone: retried next pass
                eid, status, error = event_id(key), "error", type(exc).__name__
            stats["errors"] += status == "error"
            await self._record(key, cb, eid, status, error if status == "error" else None)
        self.last = stats
        return stats

    async def _synced_event(self, callback_id: str | None) -> dict | None:
        if not callback_id:
            return None
        async with self.pool.connection() as conn:
            row = await (await conn.execute(
                "SELECT key, event_id FROM callback_sync WHERE callback_id = %s AND status = 'synced' "
                "ORDER BY synced_at DESC LIMIT 1", (callback_id,))).fetchone()
        if not row:
            return None
        return dict(row) if isinstance(row, dict) else {"key": row[0], "event_id": row[1]}

    async def _mark(self, key: str, status: str) -> None:
        async with self.pool.connection() as conn:
            await conn.execute("UPDATE callback_sync SET status = %s WHERE key = %s", (status, key))

    async def _record(self, key: str, cb: dict, eid: str, status: str, error: str | None) -> None:
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO callback_sync (key, callback_id, event_id, callback_at, status, error) "
                "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (key) DO UPDATE SET status = EXCLUDED.status, "
                "error = EXCLUDED.error, event_id = EXCLUDED.event_id, attempts = callback_sync.attempts + 1, "
                "synced_at = now()", (key, cb["callback_id"], eid, cb["callback_at"], status, error))

    async def summary(self) -> dict:
        """Counts for the Dashboard: synced, moved, failed (gave up), retrying."""
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT status, attempts >= %s AS gave_up, count(*) AS n FROM callback_sync GROUP BY 1, 2",
                (MAX_ATTEMPTS,))).fetchall()
        out = {"synced": 0, "moved": 0, "failed": 0, "retrying": 0}
        for r in rows:
            status, gave_up, n = (r["status"], r["gave_up"], r["n"]) if isinstance(r, dict) else r
            if status == "error":
                out["failed" if gave_up else "retrying"] += n
            else:
                out[status] += n
        return out

    async def reset(self) -> dict:
        """Delete the events this mirror created, forget them, and move the watermark to now."""
        async with self.pool.connection() as conn:
            rows = await (await conn.execute(
                "SELECT DISTINCT event_id FROM callback_sync WHERE status IN ('synced', 'moved')")).fetchall()
        deleted = failed = 0
        for row in rows:
            try:
                error = _failed(await self.calendar.delete(_first(row)))
            except Exception as exc:
                error = type(exc).__name__
            if error and "404" not in error and "410" not in error and "not found" not in error.lower():
                failed += 1
            else:
                deleted += 1
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM callback_sync")
            await conn.execute("INSERT INTO integration_state (key, value) VALUES (%s, to_jsonb(now()::text)) "
                               "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = now()", (WATERMARK,))
        self.replaces.clear()
        return {"deleted": deleted, "failed": failed}


def _first(row):
    return next(iter(row.values())) if isinstance(row, dict) else row[0]


class CallbackHooks:
    """What `schedule__callback` sees of the Google Calendar integration (gateway only; None in eval / CLI).

    `calendar`: the team calendar for the free-slot check (part C), None while the server is not up or when
    `CALLBACK_SLOT_CHECK=off`. `booked(id, replaces)`: a callback was booked (wakes the mirror; `replaces` = the
    callback of the same call it moves). `capacity`: callbacks one 15-minute slot holds (`CALLBACK_SLOT_CAPACITY`)."""

    def __init__(self, google=None, mirror: CallbackMirror | None = None):
        self.google, self.mirror = google, mirror
        self.capacity = max(1, int(os.environ.get("CALLBACK_SLOT_CAPACITY", "1")))
        self.check_slots = os.environ.get("CALLBACK_SLOT_CHECK", "on").strip().lower() not in ("0", "off", "false")
        self.wake = None  # asyncio.Event of the mirror loop, set by the gateway

    @property
    def calendar(self):
        return getattr(self.google, "calendar", None) if self.check_slots else None

    def booked(self, callback_id: str, replaces: str | None = None) -> None:
        if self.mirror is not None and replaces:
            self.mirror.replaces[callback_id] = replaces
        if self.wake is not None:
            self.wake.set()
