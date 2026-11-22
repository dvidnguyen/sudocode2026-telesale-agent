"""`CallbackStore`: the callback queue of the staff UI (docs/specs/callbacks-page.md).

Read-only over `btc_state` (`kind = 'callback'`, written by `schedule__callback`) and `callback_sync` (the Google
Calendar mirror, when on). Phones are masked; the customer is looked up in the CRM seed by phone.
"""

from __future__ import annotations

import json
from datetime import date, datetime

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.backoffice.customers import load_crm, mask_phone

STATUSES = ("upcoming", "overdue")


class CallbackStore:
    def __init__(self, pool: AsyncConnectionPool, crm: dict[str, dict] | None = None):
        self.pool = pool
        crm = crm if crm is not None else load_crm()
        self.by_phone = {c["phone"]: c for c in crm.values() if c.get("phone")}

    async def _rows(self, sql: str) -> list[dict]:
        async with self.pool.connection() as conn:
            conn.row_factory = dict_row
            cur = await conn.execute(sql)
            return await cur.fetchall()

    async def list(self, *, now: datetime | None = None, status: str | None = None, day: date | None = None) -> list[dict]:
        """Callbacks by time. `status`: upcoming (not before `now`) / overdue; `day`: only that date."""
        now = now or datetime.now()
        rows = await self._rows("SELECT kind, seq, data, created_at FROM btc_state WHERE kind = 'callback' ORDER BY seq")
        try:
            sync = {r["callback_id"]: r for r in await self._rows("SELECT callback_id, status, error FROM callback_sync")}
        except Exception:  # the mirror table exists only once the Google integration was opened
            sync = {}
        try:  # callers the CRM does not know are keyed by phone in `new_customers`
            new = {r["phone"]: r["customer_id"] for r in await self._rows("SELECT phone, customer_id FROM new_customers")}
        except Exception:
            new = {}
        out = []
        for r in rows:
            d = r["data"] if isinstance(r["data"], dict) else json.loads(r["data"])
            at = datetime.fromisoformat(d["callback_at"])
            customer = self.by_phone.get(d.get("customer_phone")) or {"customer_id": new.get(d.get("customer_phone"))}
            out.append({
                "callback_id": d.get("callback_id"), "callback_at": d["callback_at"], "moved_from": d.get("moved_from"),
                "note": d.get("note"), "phone": mask_phone(d.get("customer_phone")),
                "customer_id": (customer or {}).get("customer_id"), "name": (customer or {}).get("name"),
                "honorific": (customer or {}).get("honorific"), "created_at": r["created_at"].isoformat(),
                "status": "upcoming" if at >= now else "overdue",
                "calendar": (sync.get(d.get("callback_id")) or {}).get("status")})
        if status in STATUSES:
            out = [c for c in out if c["status"] == status]
        if day:
            out = [c for c in out if c["callback_at"].startswith(day.isoformat())]
        return sorted(out, key=lambda c: c["callback_at"])
