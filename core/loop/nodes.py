"""Graph nodes. Nodes that need a model or CRM are built by a factory so `build_graph` can inject them."""

from __future__ import annotations

import asyncio

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from core.identity import identify_turn
from core.identity.decide import Decider
from core.identity.evidence import mark_asked
from core.identity.model import CrmLookup, Customer
from core.loop.knowledge import Doc, Retriever, docs_block, wants_docs
from core.loop.prompts import SYSTEM_PROMPT, customer_block
from core.loop.state import CallState


def _prompt(customer: Customer | None, messages: list[BaseMessage], docs: list[Doc] | None = None) -> list[BaseMessage]:
    """System prompt + customer block + retrieved docs + full history (static parts first)."""
    system = "\n".join(p for p in (SYSTEM_PROMPT, customer_block(customer), docs_block(docs or [])) if p)
    return [SystemMessage(system), *messages]


def _drop(task: asyncio.Task) -> None:
    """Cancel a draft that is no longer needed, without an unretrieved-exception warning."""
    task.cancel()
    task.add_done_callback(lambda t: t.cancelled() or t.exception())


def make_retrieve(retriever: Retriever):
    """Retrieve node: policy docs for the last customer turn → `docs`.

    Short turns ("ừ", "thế à") are not searched and keep the previous docs (follow-ups on the same topic).
    """

    async def retrieve(state: CallState) -> dict:
        messages = state["messages"]
        text = messages[-1].text if messages and isinstance(messages[-1], HumanMessage) else ""
        return {"docs": await retriever.search(text)} if wants_docs(text) else {}

    return retrieve


def make_turn(llm: BaseChatModel, crm: CrmLookup, decider: Decider):
    """Turn node: identify the speaker while the agent drafts a reply (docs/architecture/identity.md §6.5).

    The draft uses the customer block before identification (and `docs` from the retrieve node, if any);
    if identification changes that block, the draft is dropped and the reply is generated again.
    Returns the reply and the new customer together.
    """

    async def turn(state: CallState) -> dict:
        customer = state.get("customer")
        messages = state["messages"]
        docs = state.get("docs") or []
        if not customer or not messages or not isinstance(messages[-1], HumanMessage):
            return {"messages": [await llm.ainvoke(_prompt(customer, messages, docs))]}
        n = sum(isinstance(m, HumanMessage) for m in messages)
        agent_asked = next((m.text for m in reversed(messages[:-1]) if isinstance(m, AIMessage) and m.text), "")
        assumed = mark_asked(customer, n)
        draft = asyncio.create_task(llm.ainvoke(_prompt(assumed, messages, docs)))
        try:
            updated, slots = await identify_turn(customer, messages[-1].text, agent_asked, crm, decider, turn=n)
        except BaseException:
            _drop(draft)
            raise
        if customer_block(updated) == customer_block(assumed):
            reply = await draft
        else:
            _drop(draft)
            reply = await llm.ainvoke(_prompt(updated, messages, docs))
        update: dict = {"messages": [reply]}
        if updated != customer:
            update["customer"] = updated
        if slots:
            update["slots"] = {**state.get("slots", {}), **slots}
        return update

    return turn


def make_agent(llm: BaseChatModel):
    """Agent node (after tool results): system prompt + customer block + docs + history → LLM with tools bound."""

    async def agent(state: CallState) -> dict:
        return {"messages": [await llm.ainvoke(_prompt(state.get("customer"), state["messages"], state.get("docs")))]}

    return agent
