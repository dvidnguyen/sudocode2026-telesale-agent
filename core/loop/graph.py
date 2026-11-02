"""Graph wiring for one call: nodes, edges and checkpointer. No business logic here.

    START → identify → agent ─(tool_calls)→ tools → agent ... ─(no tool_calls)→ END

Schemas: state = `CallState` (checkpointed); runtime context = `LoopContext` (not checkpointed).
Injectable: `model`, `tools`, `checkpointer`, `crm` (defaults: DeepSeek, the 9 BTC tools, no persistence,
BTC `crm.get_customer`).
Not in the graph yet: normalization, PII masking, Call Brief, guardrails.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.identity.model import CrmLookup
from core.loop.context import LoopContext
from core.loop.llm import build_model
from core.loop.nodes import make_agent, make_identify
from core.loop.state import CallState
from core.loop.tools import build_tools, load_btc_tools


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
    crm: CrmLookup | None = None,
):
    btc = load_btc_tools() if tools is None or crm is None else None
    tools = list(tools) if tools is not None else build_tools(btc)
    crm = crm or btc.crm_get_customer
    llm = (model or build_model()).bind_tools(tools)

    builder = StateGraph(CallState, context_schema=LoopContext)
    builder.add_node("identify", make_identify(crm))
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "identify")
    builder.add_edge("identify", "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
