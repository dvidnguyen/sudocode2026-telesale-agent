"""Episodic memory: one row per call (episodes) + what happened in it (episode_events)."""

from __future__ import annotations

import json
import sqlite3
from datetime import date

from core.memory.config import CHANNELS, CLOSES, EVENT_SOURCES, EVENT_TYPES, OUTCOMES
from core.memory.db import new_id


def _strip_internal(value):
    """Drop `_...` keys (e.g. _internal_price_floor_vnd) so they never reach memory."""
    if isinstance(value, dict):
        return {k: _strip_internal(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [_strip_internal(v) for v in value]
    return value


def _event(row: sqlite3.Row) -> dict:
    return {**dict(row), "payload": json.loads(row["payload"])}


class EpisodeStore:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def open(self, session_id: str, customer_id: str, channel: str, on: str) -> None:
        """Start of call. Calling twice for the same session is a no-op."""
        if channel not in CHANNELS:
            raise ValueError(f"unknown channel: {channel}")
        date.fromisoformat(on)
        with self.conn:
            self.conn.execute(
                "INSERT INTO episodes (session_id, customer_id, channel, call_date) VALUES (?, ?, ?, ?)"
                " ON CONFLICT (session_id) DO NOTHING",
                (session_id, customer_id, channel, on),
            )

    def close(self, session_id: str, summary: str, outcome: str) -> bool:
        """End of call: fill summary/outcome."""
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown outcome: {outcome}")
        with self.conn:
            cur = self.conn.execute(
                "UPDATE episodes SET summary=?, outcome=? WHERE session_id=?", (summary, outcome, session_id)
            )
        return cur.rowcount > 0

    def add_event(
        self,
        session_id: str,
        type: str,
        payload: dict | None = None,
        *,
        source: str,
        turn: int | None = None,
        ref_event_id: str | None = None,
    ) -> str:
        """Append one event. customer_id/channel/call_date are copied from the episode."""
        if type not in EVENT_TYPES:
            raise ValueError(f"unknown event type: {type}")
        if source not in EVENT_SOURCES:
            raise ValueError(f"unknown event source: {source}")
        episode = self.conn.execute("SELECT * FROM episodes WHERE session_id=?", (session_id,)).fetchone()
        if episode is None:
            raise ValueError(f"episode not opened: {session_id}")

        if type in CLOSES and ref_event_id is None:
            raise ValueError(f"{type} needs ref_event_id")
        if ref_event_id is not None:
            ref = self.conn.execute(
                "SELECT type, customer_id FROM episode_events WHERE id=?", (ref_event_id,)
            ).fetchone()
            if ref is None or ref["customer_id"] != episode["customer_id"]:
                raise ValueError(f"ref event not found for this customer: {ref_event_id}")
            if type in CLOSES and ref["type"] != CLOSES[type]:
                raise ValueError(f"{type} must reference {CLOSES[type]}, got {ref['type']}")

        event_id = new_id()
        with self.conn:
            self.conn.execute(
                "INSERT INTO episode_events (id, session_id, customer_id, channel, call_date, turn, type,"
                " payload, source, ref_event_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event_id,
                    session_id,
                    episode["customer_id"],
                    episode["channel"],
                    episode["call_date"],
                    turn,
                    type,
                    json.dumps(_strip_internal(payload or {}), ensure_ascii=False),
                    source,
                    ref_event_id,
                ),
            )
        return event_id

    def recent(self, customer_id: str, limit: int = 3) -> list[dict]:
        """Latest calls first."""
        rows = self.conn.execute(
            "SELECT * FROM episodes WHERE customer_id=? ORDER BY call_date DESC, rowid DESC LIMIT ?",
            (customer_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def events(self, customer_id: str, types: tuple[str, ...] = ()) -> list[dict]:
        """Events of a customer, oldest first, optionally filtered by type."""
        sql = "SELECT * FROM episode_events WHERE customer_id=?"
        params: list = [customer_id]
        if types:
            sql += f" AND type IN ({','.join('?' * len(types))})"
            params += types
        rows = self.conn.execute(sql + " ORDER BY call_date, id", params).fetchall()
        return [_event(r) for r in rows]

    def session_events(self, session_id: str) -> list[dict]:
        """Timeline of one call."""
        rows = self.conn.execute(
            "SELECT * FROM episode_events WHERE session_id=? ORDER BY turn, id", (session_id,)
        ).fetchall()
        return [_event(r) for r in rows]

    def open_items(self, customer_id: str) -> list[dict]:
        """Blockers / questions raised and not yet closed by a later event."""
        opens, closers = list(CLOSES.values()), list(CLOSES)
        rows = self.conn.execute(
            f"SELECT * FROM episode_events e WHERE e.customer_id=? AND e.type IN ({','.join('?' * len(opens))})"
            " AND NOT EXISTS (SELECT 1 FROM episode_events c WHERE c.ref_event_id=e.id"
            f" AND c.type IN ({','.join('?' * len(closers))}))"
            " ORDER BY e.call_date, e.id",
            [customer_id, *opens, *closers],
        ).fetchall()
        return [_event(r) for r in rows]

    def forget(self, customer_id: str) -> int:
        """Delete all calls of a customer; events go with them (ON DELETE CASCADE)."""
        with self.conn:
            cur = self.conn.execute("DELETE FROM episodes WHERE customer_id=?", (customer_id,))
        return cur.rowcount
