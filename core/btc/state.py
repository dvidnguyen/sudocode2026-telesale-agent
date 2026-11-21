"""BTC mock state in Postgres, shared by `mcp-catalog` and `mcp-order` (two processes, one mock world).

BTC's `mock_tools.py` keeps orders, once-per-customer promo use, callbacks and tickets in module globals, and its tools
read each other's: `crm.get_customer` lists orders `order.create` made, `pricing.get_quote` checks `_ONCE_USED`,
`order.update` and `handoff.transfer` both append to `_TICKETS` (ticket ids count both). `BtcStore.around(btc)` loads
the rows into the module before a tool runs and appends what it added after, under one advisory lock per schema, so
the `len()`-based ids (OD / CB / HT) stay unique across processes and orders survive a restart.

All four collections only grow (BTC never edits or deletes an entry), so rows are append-only with `seq` = position.
`json` (not `jsonb`) keeps key order. `reset` empties the table (eval runs, demo reset).
"""

from __future__ import annotations

import json
import logging
import os
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from core.btc.mock_tools import reset_state, strip_internal

log = logging.getLogger(__name__)

DDL = """CREATE TABLE IF NOT EXISTS btc_state (
  kind text NOT NULL CHECK (kind IN ('order', 'once_used', 'callback', 'ticket')),
  seq int NOT NULL,
  data json NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (kind, seq))"""
LOCK = "SELECT pg_advisory_xact_lock(hashtextextended('btc_state:' || current_schema(), 0))"


class BtcStore:
    """Postgres copy of one BTC mock module's state; one connection, opened on first use."""

    def __init__(self, uri: str):
        self.uri = uri
        self._conn = None
        self._mutex = threading.Lock()

    @classmethod
    def from_env(cls) -> BtcStore | None:
        uri = os.environ.get("HARNESS_POSTGRES_URI")
        return cls(uri) if uri else None

    def _connection(self):
        import psycopg

        if self._conn is None or self._conn.closed or self._conn.broken:
            self._conn = psycopg.connect(self.uri, connect_timeout=5)
            with self._conn.transaction():
                self._conn.execute(LOCK)  # two servers starting together: CREATE TABLE IF NOT EXISTS races otherwise
                self._conn.execute(DDL)
        return self._conn

    @contextmanager
    def around(self, btc) -> Iterator[None]:
        """Load the shared state into `btc`, run the body, append what it added; one transaction under the lock."""
        with self._mutex:
            conn = self._connection()
            with conn.transaction():
                conn.execute(LOCK)
                seen = _load(conn, btc)
                yield
                _save(conn, btc, seen)

    def reset(self, btc) -> None:
        with self._mutex:
            conn = self._connection()
            with conn.transaction():
                conn.execute(LOCK)
                conn.execute("DELETE FROM btc_state")
        reset_state(btc)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()


def _load(conn, btc) -> tuple[int, int, int, frozenset]:
    reset_state(btc)  # in place: the BTC functions hold references to these containers
    for kind, data in conn.execute("SELECT kind, data FROM btc_state ORDER BY kind, seq").fetchall():
        if kind == "order":
            btc._ORDERS[data["order_id"]] = data
        elif kind == "once_used":
            btc._ONCE_USED.add(tuple(data))  # (phone, promo_code); a list would never match the BTC check
        elif kind == "callback":
            btc._CALLBACKS.append(data)
        else:
            btc._TICKETS.append(data)
    return len(btc._ORDERS), len(btc._CALLBACKS), len(btc._TICKETS), frozenset(btc._ONCE_USED)


def _save(conn, btc, seen: tuple[int, int, int, frozenset]) -> None:
    n_orders, n_callbacks, n_tickets, once = seen
    rows = [("order", n_orders + i, o) for i, o in enumerate(list(btc._ORDERS.values())[n_orders:])]
    rows += [("callback", n_callbacks + i, c) for i, c in enumerate(btc._CALLBACKS[n_callbacks:])]
    rows += [("ticket", n_tickets + i, t) for i, t in enumerate(btc._TICKETS[n_tickets:])]
    rows += [("once_used", len(once) + i, list(u)) for i, u in enumerate(sorted(btc._ONCE_USED - once))]
    if rows:
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO btc_state (kind, seq, data) VALUES (%s, %s, %s)",
                            [(k, s, json.dumps(d, ensure_ascii=False)) for k, s, d in rows])


def runner(btc, store: BtcStore | None) -> Callable[..., dict]:
    """`run(fn, **kwargs)` for a server's tools: BTC call inside the store's load / save, internal fields stripped,
    exceptions as business errors (`tool_failed`, `state_unavailable`), never MCP errors."""

    def run(fn, **kwargs) -> dict:
        if store is None:
            return _call(fn, kwargs)
        try:
            with store.around(btc):
                return _call(fn, kwargs)
        except Exception as exc:  # Postgres down: no stale answer from an unsynced module
            log.warning("btc_state unavailable: %s", type(exc).__name__)
            return {"error": "state_unavailable", "detail": type(exc).__name__}

    return run


def _call(fn, kwargs: dict) -> dict:
    try:
        return strip_internal(fn(**kwargs))
    except Exception as exc:  # bad input inside a BTC function: a business error, not a protocol error
        return {"error": "tool_failed", "detail": f"{type(exc).__name__}: {exc}"}
