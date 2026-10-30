"""Các node của graph. Node cần model thì tạo qua factory, để `build_graph` truyền model vào (test dùng model giả)."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langgraph.graph import MessagesState

from core.loop.prompts import SYSTEM_PROMPT


def make_agent(llm: BaseChatModel):
    """Node agent: system prompt + toàn bộ lịch sử → LLM (đã bind tools)."""

    async def agent(state: MessagesState) -> dict:
        reply = await llm.ainvoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        return {"messages": [reply]}

    return agent
