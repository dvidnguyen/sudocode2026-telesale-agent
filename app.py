"""Composition root of the call agent.

Responsibility: assemble `CallAgent` from `MemoryDB` (checkpointer + long-term memory), the graph
(model + tools) and the runtime context, and expose the call lifecycle used by every gateway:
`start_call` → `respond` (per turn) → `end_call`.

State: all per-call data lives in the graph state, checkpointed per `thread_id` (= session_id).
Config: `memory_enabled=False` = `baseline_no_memory` (same graph, long-term memory set to None).
Identity: `start_call` resolves who is calling (CRM, no LLM); the graph re-checks every turn.
Memory: `start_call` builds the Call Brief for a known customer (`core/memory/brief.py`);
`end_call` writes the call into long-term memory (`core/memory/consolidate.py`).
Injectable: `model`, `tools`, `decider`, `retriever`, `extractor` (tests use fake models and `FakeDecider`;
no RAG by default).
"""

from __future__ import annotations

import time
from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langgraph.graph import START

from core.identity import resolve
from core.identity.decide import Decider
from core.loop.context import CallContext
from core.loop.graph import build_graph
from core.loop.knowledge import Retriever
from core.loop.llm import build_model
from core.memory.connect import MemoryDB
from core.loop.tools import build_tools, load_btc_tools
from core.memory.brief import build_brief
from core.memory.consolidate import channel_of, consolidate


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
    ):
        btc = load_btc_tools()  # one mock module: tools, identification and the brief see the same CRM and orders
        self.btc_tools = btc.TOOLS
        self.crm = btc.crm_get_customer
        self._extractor = extractor  # end-of-call extraction model; built on first end_call
        tools = list(tools) if tools is not None else build_tools(btc)
        self.graph = build_graph(
            model=model, tools=tools, checkpointer=db.checkpointer, crm=self.crm, decider=decider,
            retriever=retriever, brief_tools=self.btc_tools,
        )
        # baseline_no_memory: no long-term memory in the context; graph and state are unchanged.
        self.context = CallContext(long_term_memory=db.long_term_memory if memory_enabled else None)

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
        """Run one turn (customer text → agent ⇄ tools) and return the agent reply."""
        result = await self.graph.ainvoke(
            {"messages": [HumanMessage(text)]}, self._config(session_id), context=self.context
        )
        return result["messages"][-1].content

    async def end_call(self, session_id: str) -> bool:
        """Close a call: write it into long-term memory. The call state is kept in the checkpoint.

        Returns True when the call was written (memory on, known customer, first end_call of the session).
        """
        memory = self.context.long_term_memory
        values = (await self.graph.aget_state(self._config(session_id))).values
        if not memory or not values.get("customer"):
            return False
        self._extractor = self._extractor or build_model()
        return await consolidate(
            memory, self._extractor, session_id=session_id, customer=values["customer"],
            channel=values.get("channel") or channel_of(values.get("identity") or {}), on=values["on"],
            messages=values.get("messages", []),
        )
