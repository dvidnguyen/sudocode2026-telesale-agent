"""Graph nodes. Nodes that need a model or CRM are built by a factory so `build_graph` can inject them."""

from __future__ import annotations

import asyncio
import logging
import re
import time

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langchain_core.runnables import Runnable
from langgraph.runtime import Runtime

from core.identity import identify_turn
from core.identity.decide import Decider
from core.identity.evidence import mark_asked
from core.identity.model import CrmLookup, Customer
from core.knowledge.versions import version_note
from core.agent.judge import Judge, approve_state, verify_state
from core.agent.judge.questions import YES
from core.agent.judge.decide import APPROVE_FALLBACK, STRICT_TOOLS, approve_note
from core.agent.judge.questions import APPROVE_QUESTIONS
from core.knowledge.retriever import MAX_DOCS_KEPT, Doc, Retriever, docs_block, search_query
from core.agent.observe import turn_messages
from core.agent.prompts import SYSTEM_PROMPT, brief_block, call_block, customer_block, earlier_block, route_block
from core.agent.router import route as route_turn
from core.agent import guard, pii
from core.agent.context import CallContext
from core.agent.lessons import lessons_block
from core.agent.normalize import normalize_text
from core.agent.state import CallState
from core.memory.consolidate import tool_calls
from core.memory.brief import Tools, build_brief
from core.memory.config import MemoryConfig

log = logging.getLogger(__name__)
HISTORY_TURNS = MemoryConfig().history_turns  # customer turns kept as messages in the prompt
EARLIER_MAX_CHARS = 3_000  # older turns in the prompt are compressed to about this much (~900 tokens)
# What a later turn may still need from an older line: numbers (price, size, phone token), a date, a decision word.
KEEP_RX = re.compile(r"\d|\[(PHONE|ADDRESS)_|SKU-|\b(chốt|đặt|lấy|đổi|trả|hẹn|gọi lại|hủy|địa chỉ|thanh toán|chuyển khoản|COD|màu|size)\b", re.I)
class ProviderUnavailable(RuntimeError):
    """The LLM provider refused the request for a reason a retry cannot fix (no balance, bad key). The eval runner
    stops the run on it instead of writing hundreds of apology turns."""


MODEL_RETRIES = 2  # extra attempts after a provider error, with backoff (the client's own retries are immediate)
MODEL_BACKOFF_S = 1.5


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
    return compress(lines), messages[cut:]


def compress(lines: list[str], budget: int = EARLIER_MAX_CHARS) -> list[str]:
    """Older turns within `budget` characters, no model call: pleasantries go first, then long lines keep only their
    sentences with numbers or decisions, then the oldest lines go. Unchanged when they already fit."""
    if sum(map(len, lines)) <= budget:
        return lines
    short = [line for line in lines if KEEP_RX.search(line) or line.endswith("?")]
    if sum(map(len, short)) > budget:
        short = [_key_sentences(line) for line in short]
    kept: list[str] = []
    for line in reversed(short):
        if sum(map(len, kept)) + len(line) > budget:
            break
        kept.append(line)
    dropped = len(lines) - len(kept)
    return ([f"(đã lược {dropped} câu cũ không còn cần)"] if dropped else []) + kept[::-1]


def _key_sentences(line: str) -> str:
    who, _, text = line.partition(": ")
    sentences = re.split(r"(?<=[.!?])\s+", text)
    key = [s for s in sentences if KEEP_RX.search(s)] or sentences[:1]
    return f"{who}: {' '.join(key)}"


def _prompt(
    customer: Customer | None, messages: list[BaseMessage], docs: list[Doc] | None = None, brief: dict | None = None,
    note: str = "", on: str | None = None, route: dict | None = None, versions: str = "",
) -> list[BaseMessage]:
    """[system: prompt + call date + customer + Call Brief] + recent history + [system: docs + older turns + guard
    note] (only when there is any).

    The first system message is the same for every turn of a call, and the history only grows, so the provider's
    prefix cache (DeepSeek caches the longest common prefix) covers all of it; the per-turn parts (retrieved docs,
    guard note) come last. TTFT on tool turns is mostly prefill time."""
    earlier, recent = window(messages)
    head = "\n".join(p for p in (SYSTEM_PROMPT, call_block(on), customer_block(customer), brief_block(brief, customer)) if p)
    tail = "\n".join(p for p in (docs_block(docs or []), versions, earlier_block(earlier), route_block(route),
                                 lessons_block(messages), note) if p)
    return [SystemMessage(head), *recent, *([SystemMessage(tail)] if tail else [])]


def is_fallback(message: BaseMessage) -> bool:
    return isinstance(message, AIMessage) and bool(message.response_metadata.get("fallback"))


async def _invoke(llm: Runnable, prompt: list[BaseMessage]) -> AIMessage:
    """Model reply; a fixed apology (`fallback` in response_metadata) when the model still fails after retries."""
    last: Exception | None = None
    for attempt in range(MODEL_RETRIES + 1):
        try:
            reply = await llm.ainvoke(prompt)
            import re
            refs = []
            for message in prompt:
                if isinstance(message, SystemMessage):
                    refs.extend({"id": key, "version": int(version)} for key, version in
                                re.findall(r"^- \[(L-[a-zA-Z0-9-]+) v(\d+)\]", message.text, re.MULTILINE))
            reply.response_metadata["lesson_versions"] = refs
            return reply
        except Exception as exc:  # provider error (5xx / 429 / timeout): wait, then try again
            last = exc
            status = getattr(exc, "status_code", None)
            if status in (401, 402, 403):  # key / balance / permission: retrying cannot help
                raise ProviderUnavailable(f"{type(exc).__name__} {status}: {str(exc)[:160]}") from exc
            if status == 400:  # the request itself is refused (unsupported parameter, bad input): no point retrying
                break
            if attempt < MODEL_RETRIES:
                await asyncio.sleep(MODEL_BACKOFF_S * (attempt + 1))
    log.warning("agent model failed: %s", type(last).__name__)  # all attempts failed: fixed apology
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
        update: dict = {"guard_note": "", "guard_attempts": 0, "guard_force_tool": "", "guard_events": [], "judge_events": []}
        messages = state["messages"]
        last = messages[-1] if messages else None
        if isinstance(last, HumanMessage):
            # Normalized first (teencode, numbers / phones in words, units), then redacted: a phone said in
            # words is digits by the time pii.redact runs.
            normalized = normalize_text(last.text)
            masked, vault = pii.redact(normalized, state.get("pii"))
            if masked != last.text:
                update["messages"] = [HumanMessage(masked, id=last.id)]
            if masked != normalized:
                update["pii"] = vault
        return update

    return perceive


# Tools the guard may force on a regeneration (not order__create: consent). order__update (dev J073: "em đang làm thủ
# tục trả hàng" twice with no call) goes through the approve checkpoint like any call, so a forced call the customer
# did not ask for is refused there (`update_requested`).
FORCEABLE_TOOLS = ("schedule__callback", "order__update")
JUDGED_KINDS = ("unbooked",)  # layer-1 findings that Jev confirms or clears when the verify checkpoint is "on"
JUDGE_GUARD_TIMEOUT_S = 1.5  # Jev slower than this: the layer-1 finding stands (fail closed on the rule, not open)
JUDGE_BLOCK_TIMEOUT_S = 3.0  # blocking check of a risky reply: slower than this and the reply goes out (recorded)


def _refused_slot(messages: list, tool: str) -> bool:
    """The calendar refused a callback time in this turn (`slot_busy`): forcing the tool now would let the model pick
    a slot from `free` the customer never agreed to, so the regeneration asks instead."""
    if tool != "schedule__callback":
        return False
    last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
    return any(isinstance(m, ToolMessage) and m.name == tool and '"slot_busy"' in str(m.content)
               for m in messages[last_human + 1:])


def make_guard(attempts: int = 1, judge: Judge | None = None):
    """Guard node: check the final reply before it reaches the customer.

    Layer 1 (rules): long numbers are masked in place; ungrounded amounts, internal data, a human claim... → the
    reply is removed and `agent` regenerates it with a correction note (`attempts` times); still bad → fixed
    fallback reply. Layer 2 (Jev, verify mode "on"): a rule finding in `JUDGED_KINDS` ("em đặt lịch gọi lại…" with
    no tool) is put to Jev's `promise` question; below `YES` it is cleared, an error or a timeout keeps it. A reply
    the rules pass but that states something risky (`guard.risky`) is checked by Jev before it goes out: a finding in
    `guard.BLOCKING_FINDINGS` blocks it the same way, other findings are recorded; an error or a timeout lets it
    through (recorded).
    """

    async def judged(state: CallState, messages: list, found: dict) -> dict:
        if not (judge and judge.verify_mode == "on" and set(found) & set(JUDGED_KINDS)):
            return {}
        _, turn = turn_messages(messages)
        vstate = verify_state(messages, turn, docs_block(state.get("docs") or []), state.get("version_note") or "",
                              state.get("brief"))
        if not vstate:
            return {}
        try:
            out = await asyncio.wait_for(judge.verify(vstate), JUDGE_GUARD_TIMEOUT_S)
        except asyncio.TimeoutError:
            return {"error": "timeout"}
        p = (out.get("answers") or {}).get("promise")
        cleared = []
        if isinstance(p, (int, float)) and p < YES:
            cleared = [kind for kind in JUDGED_KINDS if found.pop(kind, None) is not None]
        return {"promise": p, "ms": out.get("ms"), "error": out.get("error"), "cleared": cleared}

    async def blocking(state: CallState, messages: list, text: str) -> tuple[list[str], dict]:
        """Verify findings that block a risky reply, and the record kept for the trace and the C.5 ticket."""
        if not (judge and judge.verify_mode == "on" and guard.risky(text)):
            return [], {}
        _, turn = turn_messages(messages)
        vstate = verify_state(messages, turn, docs_block(state.get("docs") or []), state.get("version_note") or "",
                              state.get("brief"))
        if not vstate:
            return [], {}
        try:
            out = await asyncio.wait_for(judge.verify(vstate), JUDGE_BLOCK_TIMEOUT_S)
        except asyncio.TimeoutError:
            return [], {"error": "timeout"}
        found = (out.get("decision") or {}).get("findings") or []
        findings = guard.blocking_findings(found, text)
        record = {k: out.get(k) for k in ("version", "model", "ms", "answers", "error")}
        return findings, {**record, "findings": findings, "flagged": [f for f in found if f not in findings],
                          **({"state": vstate} if findings else {})}

    async def check(state: CallState) -> dict:
        messages = state["messages"]
        reply = messages[-1]
        if not isinstance(reply, AIMessage) or reply.tool_calls or is_fallback(reply):
            return {"guard_note": ""}
        text = guard.mask_output(reply.text)
        extra = guard.extra_of(state.get("brief"), docs_block(state.get("docs") or []) + "\n" + (state.get("version_note") or ""))
        found = guard.problems(text, messages[:-1], extra, (state.get("brief") or {}).get("must_not_ask"))
        if guard.stalled(text):  # "em kiểm tra…" and no tool call: the lookup never happened
            found["stall"] = []
        if guard.claimed_transfer(text, messages):
            found["transfer"] = []
        if guard.PII_ACK_RX.search(text):
            found["pii_ack"] = []
        customer = state.get("customer") or {}
        others = guard.other_person(text, customer.get("candidates") or [],
                                    [m.text for m in messages if isinstance(m, HumanMessage)])
        if others:
            found["other_person"] = others
        jev = await judged(state, messages, found)
        if not found:
            blocked, record = await blocking(state, messages, text)
            if blocked:
                found["jev"], jev = blocked, record
            elif record:
                jev = record
        if not found:
            update: dict = {"guard_note": ""}
            if jev.get("cleared"):  # layer 1 flagged it, Jev said it is not an empty promise: kept, recorded
                update["guard_events"] = [*(state.get("guard_events") or []), {"kinds": jev["cleared"], "removed": "",
                                                                               "action": "cleared_by_judge", "judge": jev}]
            if text != reply.text:
                update["messages"] = [AIMessage(text, id=reply.id, response_metadata=reply.response_metadata)]
            return update
        log.info("guard: %s", found)
        tried = state.get("guard_attempts", 0)
        if tried >= attempts and set(found) == {"reask"}:
            # Asking once too often is a small fault; a canned line in place of the answer is a bigger one (KB01, KB05
            # test calls: "đổi mẫu khác" was answered with "em dùng thông tin mình đã cho lần trước").
            kept = {"kinds": ["reask"], "removed": "", "action": "kept"}
            update = {"guard_note": "", "guard_events": [*(state.get("guard_events") or []), kept]}
            if text != reply.text:
                update["messages"] = [AIMessage(text, id=reply.id, response_metadata=reply.response_metadata)]
            return update
        event = {"kinds": sorted(found), "removed": text[:200], "action": "regenerate" if tried < attempts else "fallback"}
        if jev:
            event["judge"] = jev
        events = [*(state.get("guard_events") or []), event]
        if tried < attempts:
            # a callback said to be booked but not booked: the regeneration must call the tool (gpt-4.1-mini kept
            # writing "em đặt lịch…" after the note alone, dev J094)
            force = next((t for t in found.get("unbooked") or [] if t in FORCEABLE_TOOLS and not _refused_slot(messages, t)), "")
            return {"messages": [RemoveMessage(id=reply.id)], "guard_note": guard.note(found),
                    "guard_attempts": tried + 1, "guard_force_tool": force, "guard_events": events}
        meta = {**reply.response_metadata, "fallback": "guard", "guard": sorted(found)}
        said = next((m.text for m in reversed(messages) if isinstance(m, HumanMessage)), "")
        return {"messages": [AIMessage(guard.fallback(found, said), id=reply.id, response_metadata=meta)], "guard_note": "",
                "guard_events": events}

    return check


def make_approve(judge: Judge | None):
    """Approve node (guard layer 2, checkpoint B): before `tools`, ask Jev whether a hard-to-undo tool call is
    backed by the conversation (spec guard-approve-tool). Results go to `judge_events` (trace). Shadow: the tool
    always runs. On: a refused call of a tool in `BLOCKING_TOOLS` is dropped and the agent regenerates with a note
    (closing turn: `APPROVE_NOTES_CLOSING`), once per tool per turn. A second refused call runs, so a stubborn model
    cannot loop, except for `STRICT_TOOLS`: it is replaced by the fixed `APPROVE_FALLBACK` reply and the turn ends."""

    async def approve(state: CallState) -> dict:
        messages = state["messages"]
        reply = messages[-1]
        if judge is None or not judge.approve_enabled:
            return {}
        calls = [c for c in reply.tool_calls if c["name"] in APPROVE_QUESTIONS] if isinstance(reply, AIMessage) else []
        if not calls:
            return {}
        events = list(state.get("judge_events") or [])
        blocked_before = {e["tool"] for e in events if (e.get("decision") or {}).get("action") == "block"}
        results = []
        for call in calls:
            known = tuple(v for t, v in (state.get("pii") or {}).items() if t.startswith("[ADDRESS_"))
            judged = approve_state(messages, call, state.get("brief"), known)
            out = await judge.approve(judged, call["name"])
            if (out.get("decision") or {}).get("action") == "block":
                out.setdefault("state", judged)  # masked; kept on a refusal for the C.5 ticket (core/backoffice/improve/feedback/issues.py)
                if call["name"] in blocked_before:
                    action = "block_final" if call["name"] in STRICT_TOOLS else "allowed_after_block"
                    out["decision"] = {**out["decision"], "action": action}
            results.append(out)
        events += results
        final = [r["tool"] for r in results if (r.get("decision") or {}).get("action") == "block_final"]
        if final:  # refused twice in the turn: the fixed reply, no third model call (after_approve ends the turn)
            log.info("approve: blocked again %s", final)
            text = " ".join(dict.fromkeys(APPROVE_FALLBACK[t] for t in final))
            return {"messages": [AIMessage(text, id=reply.id, response_metadata=reply.response_metadata)],
                    "guard_note": "", "judge_events": events}
        blocked = [r["tool"] for r in results if (r.get("decision") or {}).get("action") == "block"]
        if not blocked:
            return {"judge_events": events}
        log.info("approve: blocked %s", blocked)
        humans = [m for m in messages if isinstance(m, HumanMessage)]
        closing = bool(humans) and humans[-1].text.startswith("[Hệ thống:")
        said = [m.text for m in humans if not m.text.startswith("[Hệ thống:")]
        orders = bool((state.get("brief") or {}).get("orders"))
        note = "## Sửa câu trả lời\n" + "\n".join(
            "- " + approve_note(t, closing, " ".join(said[-2:]), orders) for t in blocked)
        return {"messages": [RemoveMessage(id=reply.id)], "guard_note": note,
                "guard_attempts": state.get("guard_attempts", 0) + 1, "judge_events": events}

    return approve


def after_approve(state: CallState) -> str:
    """Run the tools when the tool-call message is still there; a blocked call was removed → back to the agent;
    refused twice (`block_final`, the fixed reply is in place) → end of the turn."""
    last = state["messages"][-1] if state["messages"] else None
    if isinstance(last, AIMessage) and last.tool_calls:
        return "tools"
    final = any((e.get("decision") or {}).get("action") == "block_final" for e in state.get("judge_events") or [])
    return "__end__" if final else "agent"


def after_guard(state: CallState) -> str:
    """Regenerate when the guard left a correction note, else end the turn."""
    return "agent" if state.get("guard_note") else "__end__"


def make_retrieve(retriever: Retriever):
    """Retrieve node: policy docs for the last customer turn → `docs`; what was searched → `retrieval` (trace).

    A customer turn is searched (`search_query` adds the previous turn when this one leans on it), except a bare
    greeting / acknowledgement and the closing turn. Docs of earlier turns stay behind the new ones (`MAX_DOCS_KEPT`).
    """

    async def retrieve(state: CallState) -> dict:
        messages = state["messages"]
        if not (messages and isinstance(messages[-1], HumanMessage)):
            return {}
        query = search_query(messages)
        if not query:
            return {"retrieval": {}, "version_note": ""}
        fresh = await retriever.search(query)
        # keep the docs of earlier turns behind the new ones: "đổi size thì sao?" → "thế phí đổi là bao nhiêu?"
        seen = {d["chunk_id"] for d in fresh}
        kept = [d for d in state.get("docs") or [] if d["chunk_id"] not in seen]
        docs = (fresh + kept)[:MAX_DOCS_KEPT]
        # the customer named an order date: the harness says which policy version applies (code, not the model)
        note = version_note(query, docs, state.get("on"))
        retrieval = {"query": query, "chunk_ids": [d["chunk_id"] for d in fresh], "ms": getattr(retriever, "last_ms", None)}
        if getattr(retriever, "last_withheld", None):  # ids only: the agent and the prompt never see internal chunks
            retrieval["withheld"] = list(retriever.last_withheld)
        if note:
            retrieval["version_note"] = note
        return {"docs": docs, "retrieval": retrieval, "version_note": note}

    return retrieve


def make_route():
    """Route node: classify the customer turn (rules) → `route` = intent, tool subset, prompt hint."""

    async def route_node(state: CallState) -> dict:
        messages = state["messages"]
        text = messages[-1].text if messages and isinstance(messages[-1], HumanMessage) else ""
        closing = text.startswith("[Hệ thống:")
        has_order = any(name == "order__create" and r.get("order_id") and not r.get("error")
                        for _, name, _, r in tool_calls(messages))
        earlier = any(isinstance(m, AIMessage) and "đặt lịch gọi lại" in m.text.lower() for m in messages[-8:])
        return {"route": route_turn(text, closing=closing, has_order=has_order, previous=state.get("route"),
                                    offered_callback=earlier)}

    return route_node


def _pick(llms: dict[str, Runnable] | Runnable, state: CallState) -> Runnable:
    """The model bound to this turn's tool subset (`llms` by intent), or the single model given."""
    if not isinstance(llms, dict):
        return llms
    forced = state.get("guard_force_tool")
    if forced and f"force:{forced}" in llms:
        return llms[f"force:{forced}"]
    return llms.get((state.get("route") or {}).get("intent", "khac"), llms["khac"])


def make_turn(llms: dict[str, Runnable] | Runnable, crm: CrmLookup, decider: Decider, brief_tools: Tools | None = None):
    """Turn node: identify the speaker while the agent drafts a reply (docs/architecture/identity/README.md §6.5).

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
        rt = state.get("route")
        vn = state.get("version_note") or ""
        llm = _pick(llms, state)
        if not customer or not messages or not isinstance(messages[-1], HumanMessage):
            return {"messages": [await _invoke(llm, _prompt(customer, messages, docs, brief, on=on, route=rt, versions=vn))]}
        n = sum(isinstance(m, HumanMessage) for m in messages)
        agent_asked = next((m.text for m in reversed(messages[:-1]) if isinstance(m, AIMessage) and m.text), "")
        assumed = mark_asked(customer, n)
        draft = asyncio.create_task(_invoke(llm, _prompt(assumed, messages, docs, brief, on=on, route=rt, versions=vn)))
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
            reply = await _invoke(llm, _prompt(updated, messages, docs, new_brief, on=on, route=rt, versions=vn))
        update: dict = {"messages": [reply]}
        if new_brief is not brief:
            update["brief"] = new_brief
        if updated != customer:
            update["customer"] = updated
        if slots:
            update["slots"] = {**state.get("slots", {}), **slots}
        return update

    return turn


def make_agent(llms: dict[str, Runnable] | Runnable):
    """Agent node (after tool results or a guard note): system prompt + customer, brief, docs blocks + guard note
    + history → LLM with the tools of this turn's route."""

    async def agent(state: CallState) -> dict:
        prompt = _prompt(state.get("customer"), state["messages"], state.get("docs"), state.get("brief"),
                         state.get("guard_note") or "", on=state.get("on"), route=state.get("route"),
                         versions=state.get("version_note") or "")
        update: dict = {"messages": [await _invoke(_pick(llms, state), prompt)]}
        if state.get("guard_force_tool"):
            update["guard_force_tool"] = ""  # forced once; the reply after the tool result is free
        return update

    return agent
