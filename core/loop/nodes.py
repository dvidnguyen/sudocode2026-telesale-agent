"""Graph nodes. Nodes that need a model or CRM are built by a factory so `build_graph` can inject them."""

from __future__ import annotations

import asyncio
import time

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langgraph.runtime import Runtime

from core.identity import identify_turn
from core.identity.decide import Decider
from core.identity.evidence import mark_asked
from core.identity.model import CrmLookup, Customer
from core.loop.context import CallContext
from core.loop.knowledge import Doc, Retriever, docs_block, wants_docs
from core.loop.prompts import SYSTEM_PROMPT, brief_block, customer_block
from core.loop.state import CallState
from core.memory.brief import Tools, build_brief


def _prompt(
    customer: Customer | None, messages: list[BaseMessage], docs: list[Doc] | None = None, brief: dict | None = None,
) -> list[BaseMessage]:
    """System prompt + customer block + Call Brief + retrieved docs + full history (static parts first)."""
    parts = (SYSTEM_PROMPT, customer_block(customer), brief_block(brief, customer), docs_block(docs or []))
    system = "\n".join(p for p in parts if p)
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


def make_turn(llm: BaseChatModel, crm: CrmLookup, decider: Decider, brief_tools: Tools | None = None):
    """Turn node: identify the speaker while the agent drafts a reply (docs/architecture/identity.md §6.5).

    The draft uses the customer block before identification (and `docs` from the retrieve node, if any);
    if identification changes that block, the draft is dropped and the reply is generated again.
    A customer who becomes known mid-call (shared phone confirmed, phone typed in chat) gets a Call Brief
    before that reply (`brief_tools` + long-term memory in the context; skipped when either is missing).
    Returns the reply, the new customer and the new brief together.
    """

    async def brief_for(customer: Customer, state: CallState, runtime: Runtime[CallContext]) -> dict | None:
        """Brief to use after identification: the current one, or a new one if the speaker is newly known."""
        brief = state.get("brief")
        memory = runtime.context.long_term_memory if runtime.context else None
        if not memory or not brief_tools or customer.get("status") != "known" \
                or (brief or {}).get("customer_id") == customer["customer_id"]:
            return brief
        return await build_brief(memory, customer, state.get("on"), brief_tools, started=time.perf_counter())

    async def turn(state: CallState, runtime: Runtime[CallContext]) -> dict:
        customer = state.get("customer")
        messages = state["messages"]
        docs = state.get("docs") or []
        brief = state.get("brief")
        if not customer or not messages or not isinstance(messages[-1], HumanMessage):
            return {"messages": [await llm.ainvoke(_prompt(customer, messages, docs, brief))]}
        n = sum(isinstance(m, HumanMessage) for m in messages)
        agent_asked = next((m.text for m in reversed(messages[:-1]) if isinstance(m, AIMessage) and m.text), "")
        assumed = mark_asked(customer, n)
        draft = asyncio.create_task(llm.ainvoke(_prompt(assumed, messages, docs, brief)))
        try:
            updated, slots = await identify_turn(customer, messages[-1].text, agent_asked, crm, decider, turn=n)
        except BaseException:
            _drop(draft)
            raise
        try:
            new_brief = await brief_for(updated, state, runtime)
        except BaseException:
            _drop(draft)
            raise
        if customer_block(updated) == customer_block(assumed) \
                and brief_block(new_brief, updated) == brief_block(brief, assumed):
            reply = await draft
        else:
            _drop(draft)
            reply = await llm.ainvoke(_prompt(updated, messages, docs, new_brief))
        update: dict = {"messages": [reply]}
        if new_brief is not brief:
            update["brief"] = new_brief
        if updated != customer:
            update["customer"] = updated
        if slots:
            update["slots"] = {**state.get("slots", {}), **slots}
        return update

    return turn


def make_agent(llm: BaseChatModel):
    """Agent node (after tool results): system prompt + customer, brief and docs blocks + history → LLM with tools."""

    async def agent(state: CallState) -> dict:
        prompt = _prompt(state.get("customer"), state["messages"], state.get("docs"), state.get("brief"))
        return {"messages": [await llm.ainvoke(prompt)]}

    return agent
