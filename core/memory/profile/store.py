"""Profile memory: durable facts"""

from __future__ import annotations

from datetime import date

from psycopg_pool import AsyncConnectionPool

from core.memory.config import MemoryConfig
from core.memory.db import new_id, plain


class ProfileStore:
    def __init__(self, pool: AsyncConnectionPool, config: MemoryConfig | None = None):
        self.pool = pool
        self.config = config or MemoryConfig()

    async def set(self, customer_id: str, key: str, value: str, on: str, session_id: str | None = None,
                  source: str | None = None, turn: int | None = None) -> str:
        """Write a fact. Same value = re-confirmed (date and source refreshed); new value = new row, old row
        superseded. Returns current id."""
        fact_id, _op, _previous = await self.write(customer_id, key, value, on, session_id, source, turn)
        return fact_id

    async def write(self, customer_id: str, key: str, value: str, on: str, session_id: str | None = None,
                    source: str | None = None, turn: int | None = None) -> tuple[str, str, str | None]:
        """Like `set`, also telling what happened: (id, op, previous value); op = set | supersede | noop.
        `source` / `turn`: provenance ('turn' | 'llm' | 'seed', the turn the customer said it)."""
        if not self.config.is_allowed_key(key):
            raise ValueError(f"profile key not allowed: {key}")
        date.fromisoformat(on)
        value = str(value).strip()
        if not value:
            raise ValueError("empty profile value")

        async with self.pool.connection() as conn, conn.transaction():
            # Lock (customer, key) until commit: one current value per key under concurrent writes.
            await conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{customer_id}:{key}",))
            cur = await conn.execute(
                "SELECT id, value FROM profile_facts WHERE customer_id=%s AND key=%s AND superseded_by IS NULL",
                (customer_id, key),
            )
            old = await cur.fetchone()
            if old is not None and old["value"] == value:
                # Said again: the TTL restarts from today, provenance points at the latest call.
                await conn.execute(
                    "UPDATE profile_facts SET observed_at=GREATEST(observed_at, %s), source_session_id=%s, source=%s,"
                    " source_turn=%s WHERE id=%s AND observed_at<=%s",
                    (on, session_id, source, turn, old["id"], on),
                )
                return old["id"], "noop", value

            fact_id = new_id()
            await conn.execute(
                "INSERT INTO profile_facts (id, customer_id, key, value, observed_at, source_session_id, source,"
                " source_turn) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                (fact_id, customer_id, key, value, on, session_id, source, turn),
            )
            if old is not None:
                await conn.execute("UPDATE profile_facts SET superseded_by=%s WHERE id=%s", (fact_id, old["id"]))
        return fact_id, ("supersede" if old is not None else "set"), (old["value"] if old is not None else None)

    async def current(self, customer_id: str, on: str) -> list[dict]:
        """Current facts as of `on`, each with age_days and stale (past TTL → ask again)."""
        today = date.fromisoformat(on)
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM profile_facts WHERE customer_id=%s AND superseded_by IS NULL AND observed_at<=%s"
                " ORDER BY key",
                (customer_id, on),
            )
            rows = await cur.fetchall()
        facts = []
        for row in rows:
            if not self.config.is_allowed_key(row["key"]):
                continue
            ttl = self.config.ttl_days[row["key"]]
            age = (today - row["observed_at"]).days
            facts.append({**plain(row), "age_days": age, "stale": ttl is not None and age > ttl})
        return facts

    async def history(self, customer_id: str, key: str) -> list[dict]:
        """All values of one key, oldest first."""
        async with self.pool.connection() as conn:
            cur = await conn.execute(
                "SELECT * FROM profile_facts WHERE customer_id=%s AND key=%s ORDER BY observed_at, id",
                (customer_id, key),
            )
            return [plain(r) for r in await cur.fetchall()]

    async def forget(self, customer_id: str, key: str | None = None) -> int:
        """Delete one key or all facts of a customer (data deletion request)."""
        async with self.pool.connection() as conn:
            if key is None:
                cur = await conn.execute("DELETE FROM profile_facts WHERE customer_id=%s", (customer_id,))
            else:
                cur = await conn.execute(
                    "DELETE FROM profile_facts WHERE customer_id=%s AND key=%s", (customer_id, key)
                )
            return cur.rowcount
