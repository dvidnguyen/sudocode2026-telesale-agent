"""Graph nodes. Nodes that need a model or CRM are built by a factory so `build_graph` can inject them."""

from __future__ import annotations

import asyncio
import logging
import time

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage
from langchain_core.runnables import Runnable
from langgraph.runtime import Runtime

from core.identity import identify_turn
from core.identity.decide import Decider
from core.identity.evidence import mark_asked
from core.identity.model import CrmLookup, Customer
from core.loop.knowledge import Doc, Retriever, docs_block, wants_docs
from core.loop.prompts import SYSTEM_PROMPT, brief_block, call_block, customer_block, earlier_block
from core.loop import guard, pii
from core.loop.context import CallContext
from core.loop.state import CallState
from core.memory.brief import Tools, build_brief
from core.memory.config import MemoryConfig

log = logging.getLogger(__name__)
HISTORY_TURNS = MemoryConfig().history_turns  # customer turns kept as messages in the prompt


def window(messages: list[BaseMessage], turns: int = HISTORY_TURNS) -> tuple[list[str], list[BaseMessage]]:
    """Split history at a customer turn: (older turns as "KH:/AG:" lines, last `turns` customer turns as messages).

    Cutting before a HumanMessage never separates a tool call from its result.
    """
    starts = [i for i, m in enumerate(messages) if isinstance(m, HumanMessage)]
    if len(starts) <= turns:
        return [], messages
    cut = starts[-turns]
    lines = [f"{'KH' if isinstance(m, HumanMessage) else 'AG'}: {m.text}" for m in messages[:cut]
             if isinstance(m, (HumanMessage, AIMessage)) and m.text]
    return lines, messages[cut:]


def _prompt(
    customer: Customer | None, messages: list[BaseMessage], docs: list[Doc] | None = None, brief: dict | None = None,
    note: str = "", on: str | None = None,
) -> list[BaseMessage]:
    """System prompt + call date + customer + Call Brief + docs + older turns + guard note, then the recent
    history (static parts first)."""
    earlier, recent = window(messages)
    parts = (SYSTEM_PROMPT, call_block(on), customer_block(customer), brief_block(brief, customer),
             docs_block(docs or []), earlier_block(earlier), note)
    system = "\n".join(p for p in parts if p)
    return [SystemMessage(system), *recent]


def is_fallback(message: BaseMessage) -> bool:
    return isinstance(message, AIMessage) and bool(message.response_metadata.get("fallback"))


async def _invoke(llm: Runnable, prompt: list[BaseMessage]) -> AIMessage:
    """Model reply; a fixed apology (`fallback` in response_metadata) when the model still fails after retries."""
    try:
        return await llm.ainvoke(prompt)
    except Exception as exc:  # provider down, empty replies after all retries
        log.warning("agent model failed: %s", type(exc).__name__)
        again = any(is_fallback(m) for m in prompt)
        text = guard.FALLBACK_LLM_AGAIN if again else guard.FALLBACK_LLM
        return AIMessage(text, response_metadata={"fallback": "llm_error"})


def _drop(task: asyncio.Task) -> None:
    """Cancel a draft that is no longer needed, without an unretrieved-exception warning."""
    task.cancel()
    task.add_done_callback(lambda t: t.cancelled() or t.exception())


def make_perceive():
    """Perceive node: replace phones by vault tokens, mask CCCD / bank numbers (same message id), reset the guard.

    `CallAgent.respond` already does this before the checkpoint; here it also covers graph callers that do not.
    """

    async def perceive(state: CallState) -> dict:
        update: dict = {"guard_note": "", "guard_attempts": 0}
        messages = state["messages"]
        last = messages[-1] if messages else None
        if isinstance(last, HumanMessage):
            masked, vault = pii.redact(last.text, state.get("pii"))
            if masked != last.text:
                update["messages"] = [HumanMessage(masked, id=last.id)]
                update["pii"] = vault
        return update

    return perceive


def make_guard(attempts: int = 1):
    """Guard node: check the final reply before it reaches the customer (rules, no LLM).

    Long numbers are masked in place. Ungrounded amounts, internal data or a human claim → the reply is removed
    and `agent` regenerates it with a correction note (`attempts` times); still bad → fixed fallback reply.
    """

    async def check(state: CallState) -> dict:
        messages = state["messages"]
        reply = messages[-1]
        if not isinstance(reply, AIMessage) or reply.tool_calls or is_fallback(reply):
            return {"guard_note": ""}
        text = guard.mask_output(reply.text)
        extra = guard.extra_of(state.get("brief"), docs_block(state.get("docs") or []))
        found = guard.problems(text, messages[:-1], extra)
        if not found:
            update: dict = {"guard_note": ""}
            if text != reply.text:
                update["messages"] = [AIMessage(text, id=reply.id, response_metadata=reply.response_metadata)]
            return update
        log.info("guard: %s", found)
        tried = state.get("guard_attempts", 0)
        if tried < attempts:
            return {"messages": [RemoveMessage(id=reply.id)], "guard_note": guard.note(found),
                    "guard_attempts": tried + 1}
        meta = {**reply.response_metadata, "fallback": "guard", "guard": sorted(found)}
        return {"messages": [AIMessage(guard.fallback(found), id=reply.id, response_metadata=meta)], "guard_note": ""}

    return check


def after_guard(state: CallState) -> str:
    """Regenerate when the guard left a correction note, else end the turn."""
    return "agent" if state.get("guard_note") else "__end__"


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
        on = state.get("on")
        if not customer or not messages or not isinstance(messages[-1], HumanMessage):
            return {"messages": [await _invoke(llm, _prompt(customer, messages, docs, brief, on=on))]}
        n = sum(isinstance(m, HumanMessage) for m in messages)
        agent_asked = next((m.text for m in reversed(messages[:-1]) if isinstance(m, AIMessage) and m.text), "")
        assumed = mark_asked(customer, n)
        draft = asyncio.create_task(_invoke(llm, _prompt(assumed, messages, docs, brief, on=on)))
        try:
            updated, slots = await identify_turn(customer, messages[-1].text, agent_asked, crm, decider, turn=n,
                                                 vault=state.get("pii"))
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
            reply = await _invoke(llm, _prompt(updated, messages, docs, new_brief, on=on))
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
    """Agent node (after tool results or a guard note): system prompt + customer, brief, docs blocks + guard note
    + history → LLM with tools."""

    async def agent(state: CallState) -> dict:
        prompt = _prompt(state.get("customer"), state["messages"], state.get("docs"), state.get("brief"),
                         state.get("guard_note") or "", on=state.get("on"))
        return {"messages": [await _invoke(llm, prompt)]}

    return agent
