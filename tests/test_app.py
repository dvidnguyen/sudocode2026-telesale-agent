from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from core.loop.stores import Stores


class FakeToolModel(GenericFakeChatModel):
    """Fake model returning the given messages in order; bind_tools is a no-op."""

    def bind_tools(self, tools, **kwargs):
        return self


async def test_call_state_lives_in_checkpoint_not_ram():
    model = FakeToolModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-SN-RUN2-41-DEN"}, "id": "c1"}]),
        AIMessage("Dạ size 41 đen tạm hết ạ."),
        AIMessage("Dạ vâng ạ."),
    ]))
    agent = CallAgent(Stores(checkpointer=InMemorySaver(), long_term_memory=None), model=model)
    config = {"configurable": {"thread_id": "S001"}}

    await agent.start_call("S001", {"phone": "0984726714"}, "2026-10-17")
    assert await agent.respond("S001", "Còn size 41 đen không em?") == "Dạ size 41 đen tạm hết ạ."
    state = (await agent.graph.aget_state(config)).values
    stock = json.loads(next(m for m in state["messages"] if isinstance(m, ToolMessage)).content)
    assert stock["in_stock"] is False  # out of stock from 2026-10-17: `on` from start_call reached the tool

    assert await agent.respond("S001", "Ok em") == "Dạ vâng ạ."
    state = (await agent.graph.aget_state(config)).values
    assert len(state["messages"]) == 6
    assert state["on"] == "2026-10-17" and state["identity"] == {"phone": "0984726714"}
    await agent.end_call("S001")


def test_baseline_no_memory_drops_long_term():
    stores = Stores(checkpointer=InMemorySaver(), long_term_memory=object())
    assert CallAgent(stores, model=FakeToolModel(messages=iter([])), memory_enabled=False).context.long_term_memory is None
    assert CallAgent(stores, model=FakeToolModel(messages=iter([]))).context.long_term_memory is not None
