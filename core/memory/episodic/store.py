"""Episodic memory: one row per call (episodes) + what happened in it (episode_events)."""

from __future__ import annotations

from datetime import date

from psycopg.types.json import Jsonb
from psycopg_pool import AsyncConnectionPool

from core.memory.config import CHANNELS, CLOSES, EVENT_SOURCES, EVENT_TYPES, OUTCOMES
from core.memory.db import new_id, plain


def _strip_internal(value):
    """Drop `_...` keys (e.g. _internal_price_floor_vnd) so they never reach memory."""
    if isinstance(value, dict):
        return {k: _strip_internal(v) for k, v in value.items() if not str(k).startswith("_")}
    if isinstance(value, list):
        return [_strip_internal(v) for v in value]
    return value


def _episode(row: dict) -> dict:
    row = plain(row)
    row.pop("seq", None)  # ordering only
    return row


class EpisodeStore:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool

    async def open(self, session_id: str, customer_id: str, channel: str, on: str) -> None:
        """Start of call. Calling twice for the same session is a no-op."""
        if channel not in CHANNELS:
            raise ValueError(f"unknown channel: {channel}")
        date.fromisoformat(on)
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO episodes (session_id, customer_id, channel, call_date) VALUES (%s, %s, %s, %s)"
                " ON CONFLICT (session_id) DO NOTHING",
                (session_id, customer_id, channel, on),
            )

    async def close(self, session_id: str, summary: str, outcome: str) -> bool:
        """End of call: fill summary/outcome."""
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown outcome: {outcome}")
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "UPDATE episodes SET summary=%s, outcome=%s WHERE session_id=%s", (summary, outcome, session_id)
            )
            return cur.rowcount > 0

    async def add_event(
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
        if type in CLOSES and ref_event_id is None:
            raise ValueError(f"{type} needs ref_event_id")

        async with self.pool.connection() as conn, conn.transaction():
            cur = await conn.execute("SELECT * FROM episodes WHERE session_id=%s", (session_id,))
            episode = await cur.fetchone()
            if episode is None:
                raise ValueError(f"episode not opened: {session_id}")

            if ref_event_id is not None:
                cur = await conn.execute(
                    "SELECT type, customer_id FROM episode_events WHERE id=%s", (ref_event_id,)
                )
                ref = await cur.fetchone()
                if ref is None or ref["customer_id"] != episode["customer_id"]:
                    raise ValueError(f"ref event not found for this customer: {ref_event_id}")
                if type in CLOSES and ref["type"] != CLOSES[type]:
                    raise ValueError(f"{type} must reference {CLOSES[type]}, got {ref['type']}")

            event_id = new_id()
            await conn.execute(
                "INSERT INTO episode_events (id, session_id, customer_id, channel, call_date, turn, type,"
                " payload, source, ref_event_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    event_id,
                    session_id,
                    episode["customer_id"],
                    episode["channel"],
                    episode["call_date"],
                    turn,
                    type,
                    Jsonb(_strip_internal(payload or {})),
                    source,
                    ref_event_id,
                ),
            )
        return event_id

    async def get(self, session_id: str) -> dict | None:
        """One call, or None if not opened."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT * FROM episodes WHERE session_id=%s", (session_id,))
            row = await cur.fetchone()
            return _episode(row) if row else None

    async def recent(self, customer_id: str, limit: int = 3) -> list[dict]:
        """Latest calls first."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM episodes WHERE customer_id=%s ORDER BY call_date DESC, seq DESC LIMIT %s",
                (customer_id, limit),
            )
            return [_episode(r) for r in await cur.fetchall()]

    async def events(self, customer_id: str, types: tuple[str, ...] = ()) -> list[dict]:
        """Events of a customer, oldest first, optionally filtered by type."""
        sql = "SELECT * FROM episode_events WHERE customer_id=%s"
        params: list = [customer_id]
        if types:
            sql += " AND type = ANY(%s)"
            params.append(list(types))
        async with self.pool.connection() as conn:
            cur = await conn.execute(sql + " ORDER BY call_date, id", params)
            return [plain(r) for r in await cur.fetchall()]

    async def session_events(self, session_id: str) -> list[dict]:
        """Timeline of one call."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM episode_events WHERE session_id=%s ORDER BY turn, id", (session_id,)
            )
            return [plain(r) for r in await cur.fetchall()]

    async def open_items(self, customer_id: str) -> list[dict]:
        """Blockers / questions raised and not yet closed by a later event."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM episode_events e WHERE e.customer_id=%s AND e.type = ANY(%s)"
                " AND NOT EXISTS (SELECT 1 FROM episode_events c WHERE c.ref_event_id=e.id AND c.type = ANY(%s))"
                " ORDER BY e.call_date, e.id",
                (customer_id, list(CLOSES.values()), list(CLOSES)),
            )
            return [plain(r) for r in await cur.fetchall()]

    async def forget(self, customer_id: str) -> int:
        """Delete all calls of a customer; events go with them (ON DELETE CASCADE)."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("DELETE FROM episodes WHERE customer_id=%s", (customer_id,))
            return cur.rowcount
