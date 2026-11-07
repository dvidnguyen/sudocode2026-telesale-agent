"""Composition root of the call agent.

Responsibility: assemble `CallAgent` from `MemoryDB` (checkpointer + long-term memory), the graph
(model + tools) and the runtime context, and expose the call lifecycle used by every gateway:
`start_call` → `respond` (per turn) → `end_call`.

State: all per-call data lives in the graph state, checkpointed per `thread_id` (= session_id).
Config: `memory_enabled=False` = `baseline_no_memory` (same graph, long-term memory set to None).
Identity: `start_call` resolves who is calling (CRM, no LLM); the graph re-checks every turn.
Memory: `start_call` builds the Call Brief for a known customer (`core/memory/brief.py`);
`end_call` writes the call into long-term memory (`core/memory/consolidate.py`).
Observe: after each reply, `core/loop/observe.py` extracts intent / questions / claims / facts of the turn in
the background (`CallState.turn_notes`); the next `respond` and `end_call` wait for it. An address the
customer gave is moved into the PII vault and replaced by `[ADDRESS_n]` in the stored messages.
Business systems and memory are reached through MCP (`core/mcp`): `mcp` holds the sessions to
`mcp-catalog` (tools, CRM lookup, brief freshness) and, when present, `mcp-memory` (`MemoryProxy`; otherwise
long-term memory is `db.long_term_memory` directly). Without `mcp`, an in-process catalog server is used.
Injectable: `model`, `tools`, `decider`, `retriever`, `extractor`, `observer`, `mcp` (tests use fake models,
`FakeDecider` and the in-process server; no RAG and rules-only observe by default).
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, RemoveMessage
from langchain_core.tools import BaseTool
from langgraph.graph import START

from core.identity import resolve
from core.identity.decide import Decider
from core.loop import guard, pii
from core.loop.context import CallContext
from core.loop.graph import build_graph
from core.loop.knowledge import Retriever
from core.loop.llm import build_model
from core.loop.nodes import is_fallback
from core.loop.observe import observe_turn, turn_messages
from core.loop.tools import build_tools, in_memory_client
from core.mcp.client import MCPClient
from core.mcp.proxies import MemoryProxy, catalog_tools
from core.memory.pending import PENDING_FILE, queue_pending
from core.memory.brief import build_brief
from core.memory.connect import MemoryDB
from core.memory.consolidate import ConsolidateResult, channel_of, consolidate

log = logging.getLogger(__name__)

class CallAgent:
    def __init__(
        self,
        db: MemoryDB,
        model: BaseChatModel | None = None,
        tools: Sequence[BaseTool] | None = None,
        memory_enabled: bool = True,
        decider: Decider | None = None,
        retriever: Retriever | None = None,
        extractor: BaseChatModel | None = None,
        observer: BaseChatModel | None = None,
        mcp: MCPClient | None = None,
    ):
        # One catalog session: tools, identification and the brief see the same CRM and orders.
        self.mcp = mcp or in_memory_client()
        with_memory_server = "memory" in self.mcp.servers()
        self.btc_tools = catalog_tools(self.mcp)  # BTC `TOOLS` shape for the brief freshness check
        self.crm = self.btc_tools["crm.get_customer"]
        self._extractor = extractor  # end-of-call extraction model; built on first end_call
        self._observer = observer  # per-turn extraction model; None = rules only (no API key needed)
        self._pending: dict[str, asyncio.Task] = {}  # session_id → observe task of the last turn
        # baseline_no_memory never sees memory__search either.
        tools = list(tools) if tools is not None else build_tools(self.mcp, memory=with_memory_server and memory_enabled)
        self.graph = build_graph(
            model=model, tools=tools, checkpointer=db.checkpointer, crm=self.crm, decider=decider,
            retriever=retriever, brief_tools=self.btc_tools, client=self.mcp,
        )
        # baseline_no_memory: no long-term memory in the context; graph and state are unchanged.
        memory = MemoryProxy(self.mcp) if with_memory_server else db.long_term_memory
        self.context = CallContext(long_term_memory=memory if memory_enabled else None)

    def close(self) -> None:
        """Close the MCP sessions (stops server subprocesses started for this agent)."""
        self.mcp.close()

    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    async def start_call(self, session_id: str, identity: dict, on: str, channel: str | None = None) -> dict:
        """Open a call: resolve the customer, build the Call Brief, store both in the call state.

        Returns the Call Brief ({} when memory is off or the caller is not a known customer).
        A session that already has a customer is continued as is.
        """
        started = time.perf_counter()
        config = self._config(session_id)
        values = (await self.graph.aget_state(config)).values
        if values.get("customer"):
            return values.get("brief") or {}
        customer = resolve(identity, self.crm)
        memory = self.context.long_term_memory
        brief = {}
        if memory and customer["status"] == "known":
            brief = await build_brief(memory, customer, on, self.btc_tools, started=started)
        values = {"on": on, "identity": identity, "channel": channel or channel_of(identity),
                  "customer": customer, "slots": {}, "brief": brief}
        await self.graph.aupdate_state(config, values, as_node=START)
        return brief

    async def respond(self, session_id: str, text: str) -> str:
        """Run one turn (customer text → agent ⇄ tools) and return the agent reply.

        If the turn crashes (e.g. tool loop over the recursion limit), its partial messages are dropped and a
        fixed apology is stored and returned, so the next turn starts from a clean history.
        """
        config = self._config(session_id)
        await self._join(session_id)
        try:
            # Redacted before the checkpoint: raw phones / CCCD never reach it (perceive runs after the input is saved).
            vault = (await self.graph.aget_state(config)).values.get("pii")
            masked, vault = pii.redact(text, vault)
            turn = {"messages": [HumanMessage(masked)], "pii": vault}
            result = await self.graph.ainvoke(turn, config, context=self.context)
        except Exception as exc:
            log.warning("turn failed: %s", type(exc).__name__)
            return await self._recover(config)
        self._pending[session_id] = asyncio.create_task(self._observe(config, result))
        return result["messages"][-1].content

    async def _join(self, session_id: str) -> None:
        """Wait for the observe step of the previous turn, so turn notes are written in order."""
        task = self._pending.pop(session_id, None)
        if task is not None:
            try:
                await task
            except Exception as exc:  # never fails the call
                log.warning("observe failed: %s", type(exc).__name__)

    async def _observe(self, config: dict, values: dict) -> None:
        """Extract the last turn into `turn_notes`; an address said by the customer goes into the vault."""
        n, turn = turn_messages(values.get("messages", []))
        if not n:
            return
        note = await observe_turn(self._observer, n, turn, values.get("brief"))
        update: dict = {}
        address = note.facts.get("address")
        if address and not address.startswith("[ADDRESS_"):
            vault, token = pii.add(values.get("pii"), "ADDRESS", address)
            note.facts["address"] = token
            update["pii"] = vault
            update["messages"] = [m.model_copy(update={"content": m.text.replace(address, token)})
                                  for m in turn if isinstance(m, (HumanMessage, AIMessage)) and address in m.text]
        update["turn_notes"] = {str(n): note.to_dict()}
        await self.graph.aupdate_state(config, update, as_node="guard")

    async def _recover(self, config: dict) -> str:
        """Drop what the failed turn wrote after the customer message, then add the fallback reply."""
        messages = (await self.graph.aget_state(config)).values.get("messages", [])
        last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
        again = any(is_fallback(m) for m in messages)
        reply = AIMessage(guard.FALLBACK_LLM_AGAIN if again else guard.FALLBACK_LLM,
                          response_metadata={"fallback": "turn_error"})
        drop = [RemoveMessage(id=m.id) for m in messages[last_human + 1:]]
        await self.graph.aupdate_state(config, {"messages": [*drop, reply], "guard_note": ""}, as_node="guard")
        return reply.text

    async def end_call(self, session_id: str) -> ConsolidateResult:
        """Close a call: write it into long-term memory. The call state is kept in the checkpoint.

        Truthy when memory was changed: the call was written (memory on, known customer, first end_call of
        the session), or the customer's memory was deleted after a confirmed request (QT-06).
        `result.writes` is the BTC `memory_writes` list of the call.
        """
        await self._join(session_id)
        memory = self.context.long_term_memory
        values = (await self.graph.aget_state(self._config(session_id))).values
        if not memory or not values.get("customer"):
            return ConsolidateResult()
        call = dict(session_id=session_id, customer=values["customer"],
                    channel=values.get("channel") or channel_of(values.get("identity") or {}), on=values["on"],
                    messages=values.get("messages", []), turn_notes=values.get("turn_notes"), vault=values.get("pii"))
        if isinstance(memory, MemoryProxy):
            try:
                return await memory.consolidate(**call)  # the extractor LLM runs in the mcp-memory server
            except Exception as exc:  # server down / timeout: keep the call for `python -m core.memory.sweep --pending`
                log.warning("end_call: memory server failed (%s); queued in %s", type(exc).__name__, PENDING_FILE)
                queue_pending(call)
                return ConsolidateResult()
        self._extractor = self._extractor or build_model()
        return await consolidate(memory, self._extractor, **call)

    async def turn_notes(self, session_id: str) -> dict:
        """Turn notes of a session (after the last observe step finished)."""
        await self._join(session_id)
        return (await self.graph.aget_state(self._config(session_id))).values.get("turn_notes") or {}
