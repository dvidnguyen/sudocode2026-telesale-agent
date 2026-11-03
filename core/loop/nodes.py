"""Graph nodes. Nodes that need a model or CRM are built by a factory so `build_graph` can inject them."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from core.identity import identify_turn
from core.identity.model import CrmLookup
from core.loop.prompts import SYSTEM_PROMPT, customer_block
from core.loop.state import CallState


def make_identify(crm: CrmLookup):
    """Identify node: update `customer` from the latest customer turn before the agent answers."""

    async def identify(state: CallState) -> dict:
        customer = state.get("customer")
        messages = state["messages"]
        if not customer or not messages or not isinstance(messages[-1], HumanMessage):
            return {}
        spoken = any(isinstance(m, AIMessage) and m.content for m in messages[:-1])
        updated, slots = identify_turn(customer, messages[-1].text, crm, agent_has_spoken=spoken)
        update = {}
        if updated != customer:
            update["customer"] = updated
        if slots:
            update["slots"] = {**state.get("slots", {}), **slots}
        return update

    return identify


def make_agent(llm: BaseChatModel):
    """Agent node: system prompt + customer block + full history → LLM with tools bound."""

    async def agent(state: CallState) -> dict:
        system = "\n".join(p for p in (SYSTEM_PROMPT, customer_block(state.get("customer"))) if p)
        reply = await llm.ainvoke([SystemMessage(system), *state["messages"]])
        return {"messages": [reply]}

    return agent
