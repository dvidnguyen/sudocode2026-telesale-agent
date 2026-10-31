"""Composition root of the call agent.

Responsibility: assemble `CallAgent` from `Stores` (checkpointer + long-term memory), the graph
(model + tools) and the runtime context, and expose the call lifecycle used by every gateway:
`start_call` → `respond` (per turn) → `end_call`.

State: all per-call data lives in the graph state, checkpointed per `thread_id` (= session_id).
Config: `memory_enabled=False` = `baseline_no_memory` (same graph, long-term memory set to None).
Injectable: `model`, `tools` (tests use a fake model).
Status: Call Brief (`start_call`) and consolidation (`end_call`) are TODO.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.tools import BaseTool
from langgraph.graph import START

from core.loop.context import LoopContext
from core.loop.graph import build_graph
from core.loop.stores import Stores


class CallAgent:
    def __init__(
        self,
        stores: Stores,
        model: BaseChatModel | None = None,
        tools: Sequence[BaseTool] | None = None,
        memory_enabled: bool = True,
    ):
        self.graph = build_graph(model=model, tools=tools, checkpointer=stores.checkpointer)
        # baseline_no_memory: no long-term memory in the context; graph and state are unchanged.
        self.context = LoopContext(long_term_memory=stores.long_term_memory if memory_enabled else None)

    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    async def start_call(self, session_id: str, identity: dict, on: str) -> dict:
        """Open a call: store `on` + `identity` in the call state. Returns the Call Brief (empty until B5)."""
        await self.graph.aupdate_state(self._config(session_id), {"on": on, "identity": identity}, as_node=START)
        # TODO(B5): build_brief(identity, on) when long-term memory is enabled; measure call_brief_latency_ms
        return {}

    async def respond(self, session_id: str, text: str) -> str:
        """Run one turn (customer text → agent ⇄ tools) and return the agent reply."""
        result = await self.graph.ainvoke(
            {"messages": [HumanMessage(text)]}, self._config(session_id), context=self.context
        )
        return result["messages"][-1].content

    async def end_call(self, session_id: str) -> None:
        """Close a call. The call state is kept in the checkpoint."""
        # TODO(B4): consolidate(session_id) into profile and episodes when long-term memory is enabled
