"""What the loop sees of the MCP servers: the same shapes it used before, now backed by `MCPClient`.

- `server_for(tool)`: which server holds a BTC tool (`order__*` → `mcp-order`, the rest → `mcp-catalog`).
- `catalog_tools(client)`: `{"pricing.get_quote": fn, ...}` of sync callables (BTC's `TOOLS` shape) for the
  Call Brief freshness check and the identity CRM lookup, which run inside sync code.
- `MemoryProxy(client)`: the attribute shape of `LongTermMemory` (`profile.current`, `episodes.recent`,
  `episodes.events`, `episodes.open_items`, `forgotten_on`, `forget`) so `build_brief` is unchanged, plus
  `consolidate(...)` which runs on the server and returns `ConsolidateResult`.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from langchain_core.messages import BaseMessage, messages_to_dict

from core.mcp.client import MCPClient, ToolError
from core.memory.consolidate import ConsolidateResult

log = logging.getLogger(__name__)

CATALOG = "catalog"
ORDER = "order"
MEMORY = "memory"
BTC_NAMES = ("crm.get_customer", "catalog.search", "inventory.check", "pricing.get_quote", "order.create",
             "order.status", "order.update", "schedule.callback", "handoff.transfer")


def mcp_name(btc_name: str) -> str:
    return btc_name.replace(".", "__")


def server_for(tool: str) -> str:
    """Server of a BTC tool by its MCP name (`order__create` → `order`)."""
    return ORDER if tool.startswith("order__") else CATALOG


def catalog_tools(client: MCPClient) -> dict[str, Callable[..., dict]]:
    """BTC `TOOLS`-shaped dict of sync callables over the catalog and order servers."""
    return {name: client.sync_tool(server_for(mcp_name(name)), mcp_name(name)) for name in BTC_NAMES}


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

    async def forget(self, customer_id: str, on: str, key: str | None = None) -> int:
        args = {"customer_id": customer_id, "on": on, "key": key}
        return (await self._c.call(self._s, "memory__forget", args))["deleted"]

    async def new_customer_id(self, phone: str) -> str | None:
        return (await self._c.call(self._s, "memory__new_customer", {"phone": phone}))["customer_id"]

    async def reset(self, customer_ids: list[str], phone: str | None = None) -> dict:
        data = await self._c.call(self._s, "memory__reset", {"customer_ids": customer_ids, "phone": phone})
        return {"facts": data["facts"], "calls": data["calls"]}

    async def brief(self, customer_id: str, on: str, name: str | None = None, honorific: str | None = None) -> dict:
        """Precomputed Call Brief from the server (no freshness check); `build_brief` is the full one."""
        return await self._c.call(self._s, "memory__brief", {"customer_id": customer_id, "on": on, "name": name,
                                                             "honorific": honorific})

    async def search(self, customer_id: str, query: str, limit: int = 5) -> list[dict]:
        args = {"customer_id": customer_id, "query": query, "limit": limit}
        return (await self._c.call(self._s, "memory__search", args))["hits"]

    async def consolidate(self, *, session_id: str, customer: dict, channel: str, on: str,
                          messages: list[BaseMessage], turn_notes: dict | None = None,
                          vault: dict | None = None, extracted: dict | None = None,
                          timeout_s: float = 60.0) -> ConsolidateResult:
        """End-of-call write on the server (no LLM there: `extracted` comes from the harness's `extract_call`);
        only the address tokens of the vault are sent."""
        payload = consolidate_payload(session_id=session_id, customer=customer, channel=channel, on=on,
                                      messages=messages, turn_notes=turn_notes, vault=vault, extracted=extracted)
        data = await self._c.call(self._s, "memory__consolidate", payload, timeout_s=timeout_s)
        if "error" in data:  # timeout or server error: the caller queues the call for `sweep --pending`
            raise ToolError(f"memory__consolidate: {data.get('error')} {data.get('detail', '')}".strip())
        return ConsolidateResult(**data)


def consolidate_payload(*, session_id: str, customer: dict, channel: str, on: str, messages: list[BaseMessage],
                        turn_notes: dict | None = None, vault: dict | None = None,
                        extracted: dict | None = None) -> dict:
    """JSON-serialisable form of a consolidate call (the pending queue and the server tool share it).
    `extracted` travels too, so a replayed call does not run the model again."""
    return {"session_id": session_id, "customer": customer, "channel": channel, "on": on,
            "messages": messages_to_dict(messages), "turn_notes": turn_notes or {},
            "address_map": {k: v for k, v in (vault or {}).items() if k.startswith("[ADDRESS_")},
            "extracted": extracted}


class KnowledgeProxy:
    """`Retriever` (core.knowledge.retriever) over `mcp-knowledge`: the same docs as the in-process retriever.
    Error, timeout or a dead server → no docs (the turn goes on without policy documents) and a warning."""

    def __init__(self, client: MCPClient, variant: str, server: str = "knowledge", timeout_s: float = 6.0):
        self._c, self._s, self.variant, self.timeout_s = client, server, variant, timeout_s
        self.last_ms = 0  # search time inside the server, for traces (transport not included)
        self.last_withheld: list[dict] = []  # internal chunks matched but not returned (`QdrantRetriever.last_withheld`)

    async def search(self, query: str) -> list[dict]:
        try:
            data = await self._c.call(self._s, "knowledge__search", {"query": query, "variant": self.variant},
                                      timeout_s=self.timeout_s)
        except Exception as exc:  # ToolError, dead transport
            log.warning("knowledge__search failed: %s", type(exc).__name__)
            self.last_withheld = []
            return []
        if data.get("error"):
            log.warning("knowledge__search: %s", data["error"])
        self.last_ms = data.get("ms") or 0
        self.last_withheld = list(data.get("withheld") or [])
        return list(data.get("docs") or [])

    async def raw(self, query: str, k: int) -> list[dict]:
        """Raw top matches before the agent's rules (Tri thức "Thử tìm")."""
        try:
            data = await self._c.call(self._s, "knowledge__candidates", {"query": query, "variant": self.variant, "k": k},
                                      timeout_s=self.timeout_s)
        except Exception as exc:
            log.warning("knowledge__candidates failed: %s", type(exc).__name__)
            return []
        return list(data.get("rows") or [])

    async def reindex(self, timeout_s: float = 600.0) -> dict | None:
        """Re-embed the chunk file into Qdrant inside the server (C.5 publish); None on failure."""
        try:
            data = await self._c.call(self._s, "knowledge__reindex", {"variant": self.variant}, timeout_s=timeout_s)
        except Exception as exc:
            log.warning("knowledge__reindex failed: %s", type(exc).__name__)
            return None
        if data.get("error"):
            log.warning("knowledge__reindex: %s", data["error"])
            return None
        return data
