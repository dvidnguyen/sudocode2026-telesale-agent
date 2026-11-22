"""Scheduling provenance end to end: MCP tool → `btc_state` → the Callbacks page store."""

from __future__ import annotations

from datetime import datetime

from core.backoffice.callbacks import CallbackStore
from core.btc.mock_tools import load_btc_tools
from core.btc.state import BtcStore
from core.mcp.client import MCPClient
from mcp_servers.catalog.server import btc_servers  # noqa: F401  (btc_servers uses both servers)


async def test_normalised_callback_keeps_the_requested_time_for_the_callbacks_page(pool, schema_uri):
    """The wrapper books the next opening; `/callbacks` must still show what the customer asked for (moved_from)."""
    store = BtcStore(schema_uri)
    try:
        with MCPClient(btc_servers(load_btc_tools(), store)) as client:
            out = await client.call("catalog", "schedule__callback", {
                "customer_phone": "0984726714", "callback_at": "2026-10-17T08:00",
                "requested_at": "2026-10-16T22:00"})
        assert out["callback_at"] == "2026-10-17T08:00" and out["moved_from"] == "2026-10-16T22:00"
        rows = await CallbackStore(pool).list(now=datetime(2026, 10, 16, 12, 0))
        assert rows[0]["callback_at"] == "2026-10-17T08:00" and rows[0]["moved_from"] == "2026-10-16T22:00"
    finally:
        store.close()
