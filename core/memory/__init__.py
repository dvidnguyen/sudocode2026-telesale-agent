"""Long-term memory: what is remembered about a customer across calls.

- Profile (`profile/`): durable facts; a new value supersedes the old one; TTL per key.
- Episodic (`episodic/`): one row per call plus dated events (what happened, when).

Short-term (per-call state) is the LangGraph checkpointer (`CallState` in `core/agent`).
`connect.py`: `open_db()` opens both layers on one Postgres pool.
"""

from psycopg_pool import AsyncConnectionPool

from core.memory.episodic.store import EpisodeStore
from core.memory.profile.store import ProfileStore


class LongTermMemory:
    def __init__(self, pool: AsyncConnectionPool):
        self.pool = pool
        self.profile = ProfileStore(pool)
        self.episodes = EpisodeStore(pool)

    async def forget(self, customer_id: str, on: str, key: str | None = None) -> int:
        """Data deletion request (QT-06): delete one profile fact (`key`) or everything, and remember the request
        date for a full deletion. Returns the number of profile facts deleted."""
        if key is not None:
            return await self.profile.forget(customer_id, key)
        await self.episodes.forget(customer_id)
        async with self.pool.connection() as conn:
            await conn.execute(
                "INSERT INTO forgotten (customer_id, requested_on) VALUES (%s, %s)"
                " ON CONFLICT (customer_id) DO UPDATE SET requested_on = EXCLUDED.requested_on",
                (customer_id, on),
            )
        return await self.profile.forget(customer_id)

    async def reset(self, customer_ids: list[str], phone: str | None = None) -> dict:
        """Test reset (test console): delete profile, calls and any deletion request of `customer_ids`, so a CRM
        customer starts again from the BTC seed; with `phone`, also drop its new-caller mapping (a first-time caller
        again). Unlike `forget`, nothing is kept. Returns the number of facts and calls deleted."""
        facts = calls = 0
        for customer_id in customer_ids:
            calls += await self.episodes.forget(customer_id)
            facts += await self.profile.forget(customer_id)
        async with self.pool.connection() as conn:
            await conn.execute("DELETE FROM forgotten WHERE customer_id = ANY(%s)", (customer_ids,))
            if phone:
                await conn.execute("DELETE FROM new_customers WHERE phone=%s", (phone,))
        return {"facts": facts, "calls": calls}

    async def forgotten_on(self, customer_id: str) -> str | None:
        """Date of the customer's data deletion request, or None."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT requested_on FROM forgotten WHERE customer_id=%s", (customer_id,))
            row = await cur.fetchone()
            return row["requested_on"].isoformat() if row else None

    async def new_customer_id(self, phone: str) -> str | None:
        """Provisional id of a caller not in the CRM who called from `phone` before, or None."""
        async with self.pool.connection() as conn:
            cur = await conn.execute("SELECT customer_id FROM new_customers WHERE phone=%s", (phone,))
            row = await cur.fetchone()
            return row["customer_id"] if row else None

    async def register_new_customer(self, phone: str, customer_id: str, on: str) -> str:
        """Keep `phone` → `customer_id` (first registration wins); returns the id stored for the phone."""
        async with self.pool.connection() as conn:
            await conn.execute("INSERT INTO new_customers (phone, customer_id, first_seen) VALUES (%s, %s, %s)"
                               " ON CONFLICT (phone) DO NOTHING", (phone, customer_id, on))
            cur = await conn.execute("SELECT customer_id FROM new_customers WHERE phone=%s", (phone,))
            return (await cur.fetchone())["customer_id"]
