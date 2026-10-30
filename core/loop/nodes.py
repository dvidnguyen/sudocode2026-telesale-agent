"""Graph nodes. Nodes that need a model are built by a factory so `build_graph` can inject it."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from core.loop.prompts import SYSTEM_PROMPT
from core.loop.state import CallState


def make_agent(llm: BaseChatModel):
    """Agent node: system prompt + full history → LLM with tools bound."""

    async def agent(state: CallState) -> dict:
        reply = await llm.ainvoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    return agent
