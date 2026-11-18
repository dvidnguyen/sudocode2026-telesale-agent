"""What the loop sees of the MCP servers: the same shapes it used before, now backed by `MCPClient`.

- `catalog_tools(client)`: `{"pricing.get_quote": fn, ...}` of sync callables (BTC's `TOOLS` shape) for the
  Call Brief freshness check and the identity CRM lookup, which run inside sync code.
- `MemoryProxy(client)`: the attribute shape of `LongTermMemory` (`profile.current`, `episodes.recent`,
  `episodes.events`, `episodes.open_items`, `forgotten_on`, `forget`) so `build_brief` is unchanged, plus
  `consolidate(...)` which runs on the server and returns `ConsolidateResult`.
"""

from __future__ import annotations

from collections.abc import Callable

from langchain_core.messages import BaseMessage, messages_to_dict

from core.mcp.client import MCPClient, ToolError
from core.memory.consolidate import ConsolidateResult

CATALOG = "catalog"
MEMORY = "memory"
BTC_NAMES = ("crm.get_customer", "catalog.search", "inventory.check", "pricing.get_quote", "order.create",
             "order.status", "order.update", "schedule.callback", "handoff.transfer")


def mcp_name(btc_name: str) -> str:
    return btc_name.replace(".", "__")


def catalog_tools(client: MCPClient, server: str = CATALOG) -> dict[str, Callable[..., dict]]:
    """BTC `TOOLS`-shaped dict of sync callables over the catalog server."""
    return {name: client.sync_tool(server, mcp_name(name)) for name in BTC_NAMES}


class _Profile:
    def __init__(self, client: MCPClient, server: str):
        self._c, self._s = client, server

    async def current(self, customer_id: str, on: str) -> list[dict]:
        return (await self._c.call(self._s, "memory__profile", {"customer_id": customer_id, "on": on}))["facts"]

    async def history(self, customer_id: str, key: str) -> list[dict]:
        return (await self._c.call(self._s, "memory__profile_history", {"customer_id": customer_id, "key": key}))["history"]


class _Episodes:
    def __init__(self, client: MCPClient, server: str):
        self._c, self._s = client, server

    async def recent(self, customer_id: str, limit: int = 3) -> list[dict]:
        return (await self._c.call(self._s, "memory__episodes", {"customer_id": customer_id, "limit": limit}))["episodes"]

    async def get(self, session_id: str) -> dict | None:
        return (await self._c.call(self._s, "memory__episode", {"session_id": session_id}))["episode"]

    async def events(self, customer_id: str, types: tuple[str, ...] = ()) -> list[dict]:
        args = {"customer_id": customer_id, "types": list(types)}
        return (await self._c.call(self._s, "memory__events", args))["events"]

    async def open_items(self, customer_id: str) -> list[dict]:
        return (await self._c.call(self._s, "memory__open_items", {"customer_id": customer_id}))["items"]

    async def session_events(self, session_id: str) -> list[dict]:
        return (await self._c.call(self._s, "memory__timeline", {"session_id": session_id}))["events"]


class MemoryProxy:
    """`LongTermMemory` shape over the memory server."""

    def __init__(self, client: MCPClient, server: str = MEMORY):
        self._c, self._s = client, server
        self.profile = _Profile(client, server)
        self.episodes = _Episodes(client, server)

    async def forgotten_on(self, customer_id: str) -> str | None:
        return (await self._c.call(self._s, "memory__forgotten_on", {"customer_id": customer_id}))["date"]

    async def forget(self, customer_id: str, on: str) -> None:
        await self._c.call(self._s, "memory__forget", {"customer_id": customer_id, "on": on})

    async def new_customer_id(self, phone: str) -> str | None:
        return (await self._c.call(self._s, "memory__new_customer", {"phone": phone}))["customer_id"]

    async def brief(self, customer_id: str, on: str, name: str | None = None, honorific: str | None = None) -> dict:
        """Precomputed Call Brief from the server (no freshness check); `build_brief` is the full one."""
        return await self._c.call(self._s, "memory__brief", {"customer_id": customer_id, "on": on, "name": name,
                                                             "honorific": honorific})

    async def search(self, customer_id: str, query: str, limit: int = 5) -> list[dict]:
        args = {"customer_id": customer_id, "query": query, "limit": limit}
        return (await self._c.call(self._s, "memory__search", args))["hits"]

    async def consolidate(self, *, session_id: str, customer: dict, channel: str, on: str,
                          messages: list[BaseMessage], turn_notes: dict | None = None,
                          vault: dict | None = None, timeout_s: float = 60.0) -> ConsolidateResult:
        """End-of-call write on the server (one LLM call there); only the address tokens of the vault are sent."""
        payload = consolidate_payload(session_id=session_id, customer=customer, channel=channel, on=on,
                                      messages=messages, turn_notes=turn_notes, vault=vault)
        data = await self._c.call(self._s, "memory__consolidate", payload, timeout_s=timeout_s)
        if "error" in data:  # timeout or server error: the caller queues the call for `sweep --pending`
            raise ToolError(f"memory__consolidate: {data.get('error')} {data.get('detail', '')}".strip())
        return ConsolidateResult(**data)


def consolidate_payload(*, session_id: str, customer: dict, channel: str, on: str, messages: list[BaseMessage],
                        turn_notes: dict | None = None, vault: dict | None = None) -> dict:
    """JSON-serialisable form of a consolidate call (the pending queue and the server tool share it)."""
    return {"session_id": session_id, "customer": customer, "channel": channel, "on": on,
            "messages": messages_to_dict(messages), "turn_notes": turn_notes or {},
            "address_map": {k: v for k, v in (vault or {}).items() if k.startswith("[ADDRESS_")}}
