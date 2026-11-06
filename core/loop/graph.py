"""Graph wiring for one call: nodes, edges and checkpointer. No business logic here.

    START → [retrieve] → turn ─(tool_calls)→ tools → agent ─(tool_calls)→ tools ... ─(no tool_calls)→ END

`retrieve` (only when a `retriever` is given) puts policy docs for the turn in `docs`;
`turn` identifies the speaker while drafting the first reply of the turn; `agent` answers after tool results.

Schemas: state = `CallState` (checkpointed); runtime context = `CallContext` (not checkpointed).
Injectable: `model`, `tools`, `checkpointer`, `crm`, `decider`, `retriever`, `brief_tools` (defaults: DeepSeek, the 9 BTC
tools, no persistence, BTC `crm.get_customer`, `LLMDecider` on DeepSeek, no RAG).
Agent model calls are retried (`AGENT_ATTEMPTS`): the provider sometimes returns 5xx or an empty response.
Not in the graph yet: normalization, PII masking, guardrails. The Call Brief is built at `start_call`,
or in `turn` when the speaker becomes known mid-call.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.identity.decide import Decider, LLMDecider
from core.identity.model import CrmLookup
from core.loop.context import CallContext
from core.loop.knowledge import Retriever
from core.loop.llm import build_model
from core.loop.nodes import make_agent, make_retrieve, make_turn
from core.loop.state import CallState
from core.loop.tools import build_tools, load_btc_tools
from core.memory.brief import Tools

AGENT_ATTEMPTS = 3  # agent model calls per reply, including the first


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
    crm: CrmLookup | None = None,
    decider: Decider | None = None,
    retriever: Retriever | None = None,
    brief_tools: Tools | None = None,
):
    btc = load_btc_tools() if tools is None or crm is None else None
    tools = list(tools) if tools is not None else build_tools(btc)
    crm = crm or btc.crm_get_customer
    llm = (model or build_model()).bind_tools(tools).with_retry(stop_after_attempt=AGENT_ATTEMPTS)
    decider = decider or LLMDecider(factory=build_model)  # model built on first identify call

    builder = StateGraph(CallState, context_schema=CallContext)
    builder.add_node("turn", make_turn(llm, crm, decider, brief_tools))
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools))
    if retriever:
        builder.add_node("retrieve", make_retrieve(retriever))
        builder.add_edge(START, "retrieve")
        builder.add_edge("retrieve", "turn")
    else:
        builder.add_edge(START, "turn")
    builder.add_conditional_edges("turn", tools_condition)
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
