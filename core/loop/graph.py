"""Graph wiring for one call: nodes, edges and checkpointer. No business logic here.

    START → agent ─(tool_calls)→ tools → agent ... ─(no tool_calls)→ END

Schemas: state = `CallState` (checkpointed); runtime context = `LoopContext` (not checkpointed).
Injectable: `model`, `tools`, `checkpointer` (defaults: DeepSeek, the 9 BTC tools, no persistence).
Not in the graph yet: normalization, PII masking, customer identification, Call Brief, guardrails.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.loop.context import LoopContext
from core.loop.llm import build_model
from core.loop.nodes import make_agent
from core.loop.state import CallState
from core.loop.tools import build_tools


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
):
    tools = list(tools) if tools is not None else build_tools()
    llm = (model or build_model()).bind_tools(tools)

    builder = StateGraph(CallState, context_schema=LoopContext)
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
