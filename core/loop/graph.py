"""Vòng lặp harness: agent ↔ tools. File này chỉ nối node; logic nằm ở nodes / tools / prompts.

    START → agent ─(có tool_calls)→ tools → agent ... ─(không còn tool_calls)→ END

Bản tối thiểu: chưa có normalize, PII, nhận diện khách, Call Brief, guardrail.
`model`, `tools`, `checkpointer` truyền từ ngoài vào được, nên test dùng model giả + InMemorySaver.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.tools import BaseTool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.loop.context import LoopContext
from core.loop.llm import build_model
from core.loop.nodes import make_agent
from core.loop.tools import build_tools


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
):
    tools = list(tools) if tools is not None else build_tools()
    llm = (model or build_model()).bind_tools(tools)

    builder = StateGraph(MessagesState, context_schema=LoopContext)
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools))
    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", tools_condition)
    builder.add_edge("tools", "agent")
    return builder.compile(checkpointer=checkpointer)
