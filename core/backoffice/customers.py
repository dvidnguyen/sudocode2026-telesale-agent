"""`CustomerStore`: the customer list and profile view of the staff UI (docs/specs/customers-page.md).

Read-only SQL over the memory tables (`profile_facts`, `episodes`, `forgotten`, `new_customers`) plus the CRM seed.
Deleting a customer's data (QT-06) is not here: the route calls `LongTermMemory.forget` through the agent.
Phones are shown masked; the fact values are already PII-masked by the memory layer.
"""

from __future__ import annotations

import json
from datetime import date

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.btc.mock_tools import btc_dir
from core.memory.config import FACT_TTL_DAYS


def mask_phone(phone: str | None) -> str | None:
    """0901234567 → 0901***567."""
    digits = "".join(c for c in phone or "" if c.isdigit())
    return f"{digits[:4]}***{digits[-3:]}" if len(digits) >= 8 else None


def load_crm() -> dict[str, dict]:
    """{customer_id: customer} from the BTC CRM seed (read-only)."""
    raw = json.loads((btc_dir() / "catalog" / "crm_seed.json").read_text(encoding="utf-8"))
    return {c["customer_id"]: c for c in raw["customers"]}


def fact_view(row: dict, on: date) -> dict:
    """One profile fact with its age and whether its TTL ran out on `on` (None TTL: kept until corrected)."""
    ttl = FACT_TTL_DAYS.get(row["key"])
    age = (on - row["observed_at"]).days
    return {"key": row["key"], "value": row["value"], "observed_at": row["observed_at"].isoformat(), "age_days": age,
            "ttl_days": ttl, "stale": ttl is not None and age > ttl, "source_session_id": row["source_session_id"]}


class CustomerStore:
    def __init__(self, pool: AsyncConnectionPool, crm: dict[str, dict] | None = None):
        self.pool = pool
        self.crm = crm if crm is not None else load_crm()

    async def _rows(self, sql: str, *args) -> list[dict]:
        async with self.pool.connection() as conn:
            conn.row_factory = dict_row
            cur = await conn.execute(sql, args)
            return await cur.fetchall()

    async def list(self, *, q: str | None = None, on: date | None = None, limit: int = 200) -> list[dict]:
        """Customers the system knows: CRM seed, callers registered as new, and any id memory holds a row for."""
        on = on or date.today()
        episodes = {r["customer_id"]: r for r in await self._rows(
            """SELECT customer_id, count(*) AS n_calls, max(call_date) AS last_call,
                      (array_agg(outcome ORDER BY call_date DESC, seq DESC))[1] AS last_outcome
               FROM episodes GROUP BY customer_id""")}
        facts: dict[str, list[dict]] = {}
        for r in await self._rows("SELECT customer_id, key, value, observed_at, source_session_id FROM profile_facts "
                                  "WHERE superseded_by IS NULL"):
            facts.setdefault(r["customer_id"], []).append(r)
        new = {r["customer_id"]: r for r in await self._rows("SELECT phone, customer_id, first_seen FROM new_customers")}
        forgotten = {r["customer_id"] for r in await self._rows("SELECT customer_id FROM forgotten")}
        out = []
        for cid in sorted(set(self.crm) | set(new) | set(episodes) | set(facts)):
            crm, ep = self.crm.get(cid), episodes.get(cid)
            views = [fact_view(f, on) for f in facts.get(cid, [])]
            out.append({
                "customer_id": cid, "name": (crm or {}).get("name"), "honorific": (crm or {}).get("honorific"),
                "phone": mask_phone((crm or {}).get("phone") or (new.get(cid) or {}).get("phone")),
                "region": (crm or {}).get("region"), "source": "crm" if crm else "new",
                "n_calls": ep["n_calls"] if ep else 0, "last_call": ep["last_call"].isoformat() if ep else None,
                "last_outcome": ep["last_outcome"] if ep else None, "n_facts": len(views),
                "n_stale": sum(v["stale"] for v in views), "forgotten": cid in forgotten})
        if q:
            needle = q.strip().lower()
            out = [c for c in out if needle in " ".join(str(c[k] or "") for k in ("customer_id", "name", "phone")).lower()]
        return out[:limit]

    async def detail(self, customer_id: str, *, on: date | None = None) -> dict | None:
        """Profile facts with age / stale flag, open and superseded values, calls. None when nothing is known."""
        on = on or date.today()
        crm = self.crm.get(customer_id)
        facts = await self._rows(
            "SELECT id, key, value, observed_at, source_session_id, superseded_by FROM profile_facts "
            "WHERE customer_id = %s ORDER BY key, observed_at DESC", customer_id)
        episodes = await self._rows(
            "SELECT session_id, channel, call_date, summary, outcome FROM episodes WHERE customer_id = %s "
            "ORDER BY call_date DESC, seq DESC", customer_id)
        forgotten = await self._rows("SELECT requested_on FROM forgotten WHERE customer_id = %s", customer_id)
        new = await self._rows("SELECT phone FROM new_customers WHERE customer_id = %s", customer_id)
        if not (crm or facts or episodes or forgotten or new):
            return None
        current = [fact_view(f, on) for f in facts if f["superseded_by"] is None]
        return {
            "customer_id": customer_id, "name": (crm or {}).get("name"), "honorific": (crm or {}).get("honorific"),
            "phone": mask_phone((crm or {}).get("phone") or (new[0]["phone"] if new else None)),
            "region": (crm or {}).get("region"),
            "channels": {"zalo": bool((crm or {}).get("zalo_id")), "facebook": bool((crm or {}).get("fb_id"))},
            "orders": [{"order_id": o.get("order_id"), "status": o.get("status")} for o in (crm or {}).get("orders") or []],
            "forgotten_on": forgotten[0]["requested_on"].isoformat() if forgotten else None,
            "facts": current,
            "superseded": [{"key": f["key"], "value": f["value"], "observed_at": f["observed_at"].isoformat()}
                           for f in facts if f["superseded_by"] is not None],
            "episodes": [{**e, "call_date": e["call_date"].isoformat()} for e in episodes]}
