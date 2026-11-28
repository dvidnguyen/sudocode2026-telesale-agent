"""Composition root of the call agent.

Responsibility: assemble `CallAgent` from `MemoryDB` (checkpointer + long-term memory), the graph
(model + tools) and the runtime context, and expose the call lifecycle used by every gateway:
`start_call` → `respond` (per turn) → `end_call`.

State: all per-call data lives in the graph state, checkpointed per `thread_id` (= session_id).
Config: `memory_enabled=False` = `baseline_no_memory` (same graph, long-term memory set to None).
Identity: `start_call` resolves who is calling (CRM, no LLM); the graph re-checks every turn.
Memory: `start_call` builds the Call Brief for a known customer (`core/memory/brief.py`);
`end_call` writes the call into long-term memory (`core/memory/consolidate.py`).
Observe: after each reply, `core/agent/observe.py` extracts intent / questions / claims / facts of the turn in
the background (`CallState.turn_notes`); the next `respond` and `end_call` wait for it. An address the
customer gave is moved into the PII vault and replaced by `[ADDRESS_n]` in the stored messages.
Business systems and memory are reached through MCP (`core/mcp`): `mcp` holds the sessions to
`mcp-catalog` (tools, CRM lookup, brief freshness) and, when present, `mcp-memory` (`MemoryProxy`; otherwise
long-term memory is `db.long_term_memory` directly). Without `mcp`, an in-process catalog server is used.
Copilot (C.6, core/agent/copilot.py): `suggest` / `rewrite` / `decide` draft a reply without sending it, `revise` edits
the sentence being typed, `send_reply` stores what the staff member sent; write tools wait for approval. A second graph over the same checkpointer.
Injectable: `model`, `tools`, `decider`, `retriever`, `extractor`, `observer`, `mcp` (tests use fake models,
`FakeDecider` and the in-process server; no RAG and rules-only observe by default).
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from collections.abc import Callable, Sequence
from contextlib import asynccontextmanager

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage, RemoveMessage
from langchain_core.tools import BaseTool
from langgraph.graph import START
from langgraph.types import Command

from config.env import optional_env
from core.identity import resolve
from core.identity.decide import Decider, questions_for
from core.identity.evidence import asking_due, mark_asked
from core.identity.extract import phones_in
from core.agent import copilot, guard, pii
from core.agent.context import CallContext
from core.agent.graph import build_graph
from core.agent.judge import Judge, verify_state
from core.knowledge.retriever import Retriever, docs_block
from core.llm.factory import build_model
from core.agent.nodes import JUDGED_KINDS, ProviderUnavailable, is_fallback
from core.agent.normalize import normalize_text
from core.agent.observe import call_products, focus_sku_of, observe_turn, turn_messages
from core.agent.prompts import CLOSING_CUE, FILLER_LINES, filler_topic, tool_cue
from core.agent.tools import build_tools, in_memory_client
from core.mcp.client import MCPClient
from core.mcp.proxies import MemoryProxy, catalog_tools
from core.memory.pending import PENDING_FILE, queue_pending
from core.memory.brief import build_brief
from core.memory.connect import MemoryDB
from core.memory.consolidate import (ConsolidateResult, channel_of, consolidate, extract_call, extracted_to_dict,
                                     new_caller, outcome_from_tools, tool_events)
from core.backoffice.improve.feedback.issues import append_issue, block_final_issue, verify_block_issue
from core.observability.tracing import step, stream_step
from core.observability.usage import UsageMeter
from langsmith import get_current_run_tree

# BTC handoff_brief.schema.json `escalation_reason`; only these codes leave the agent (never model-written text).
HANDOFF_REASONS = ("cau_hoi_y_te", "ngoai_pham_vi_tai_lieu", "khach_yeu_cau_gap_nguoi", "khieu_nai_nghiem_trong",
                   "loi_he_thong", "khach_mat_kien_nhan", "khac")
log = logging.getLogger(__name__)
COPILOT_HINT = "## Sửa câu trả lời\n- Nhân viên muốn viết lại câu vừa soạn: {hint}. Giữ đúng số liệu và chính sách đã tra."
REVISE_TIMEOUT_S = 12
# End of a sentence: . ? ! … followed by whitespace, or a newline. A dot inside "4.401.000đ" is not one, and a
# final dot is only confirmed when the next chunk starts with a space (the turn's last sentence is sent at the end).
SENTENCE_END_RX = re.compile(r"[.?!…](?=\s)|\n")
HOLD_MAX_WORDS = 15  # a short opening without numbers after a "let me check" may itself be one: held


def _sentence_end(text: str, after: int) -> int | None:
    """Index just past the last sentence end beyond `after`, or None."""
    ends = [m.end() for m in SENTENCE_END_RX.finditer(text)]
    return ends[-1] if ends and ends[-1] > after else None


CLOSING_OPENER = "Dạ, "  # said at once on the closing turn (TTFT); the model's reply continues it
OPENER_RX = re.compile(r"^\s*dạ(?!\w)\s*[,.!]?\s*", re.I)


LOWER_AFTER_OPENER = {"em", "anh", "chị", "cô", "chú", "bác", "bạn", "mình", "vâng", "cảm", "chúc", "hẹn", "rất", "xin"}


def after_opener(text: str) -> str:
    """The model's reply after the harness's "Dạ, ": its own leading "Dạ" dropped; a pronoun or a polite word that
    starts it goes to lower case ("Em cảm ơn" → "em cảm ơn"), a name or a product stays as written."""
    rest = OPENER_RX.sub("", text, count=1)
    first = rest.split(" ", 1)[0]
    return first.lower() + rest[len(first):] if first.lower() in LOWER_AFTER_OPENER else rest


# The model's own acknowledgement ("Dạ", "Vâng ạ,", "Dạ vâng ạ.") at the start of a reply.
ACK_RX = re.compile(r"^\s*(?:(?:dạ|vâng)(?!\w)(?:\s+ạ(?!\w))?\s*[,.!]?\s*)+", re.I)


def after_filler(text: str) -> str:
    """The model's reply after a harness filler sentence: its leading "Dạ" / "Vâng" dropped, first letter capitalized.
    A reply that is nothing but the acknowledgement stays as it is."""
    rest = ACK_RX.sub("", text, count=1)
    return text if rest == text or not rest else rest[:1].upper() + rest[1:]


INTERRUPTED = "(khách ngắt lời)"


def heard_prefix(full: str, heard: str) -> str:
    """The longest word prefix of `full` that also starts `heard`'s words (spacing and case do not matter)."""
    words, said = full.split(), heard.split()
    n = 0
    while n < min(len(words), len(said)) and words[n].strip(".,!?…").lower() == said[n].strip(".,!?…").lower():
        n += 1
    return " ".join(words[:n])


class CopilotError(RuntimeError):
    """A copilot step that does not fit the call's state. `code`: busy | draft_pending | no_open_turn | not_an_action |
    no_draft | bad_edit | nothing_to_fix | edit_failed. `message`: what the staff member reads, when the code is not enough."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(code)
        self.code, self.message = code, message


class CallAgent:
    def __init__(
        self,
        db: MemoryDB,
        model: BaseChatModel | None = None,
        tools: Sequence[BaseTool] | None = None,
        memory_enabled: bool = True,
        decider: Decider | None = None,
        retriever: Retriever | None = None,
        extractor: BaseChatModel | None = None,
        observer: BaseChatModel | None = None,
        mcp: MCPClient | None = None,
        judge: Judge | None = None,
        callbacks=None,
    ):
        # One catalog session: tools, identification and the brief see the same CRM and orders.
        self.mcp = mcp or in_memory_client()
        with_memory_server = "memory" in self.mcp.servers()
        self.btc_tools = catalog_tools(self.mcp)  # BTC `TOOLS` shape for the brief freshness check
        self.crm = self.btc_tools["crm.get_customer"]
        self._extractor = extractor  # end-of-call extraction model; built on first end_call
        self._observer = observer  # per-turn extraction model; None = rules only (no API key needed)
        self._judge = judge or Judge()  # guard layer 2, HARNESS_JUDGE=off by default; runs in the observe step
        self._pending: dict[str, asyncio.Task] = {}  # session_id → observe task of the last turn
        self.stream_stats: dict[str, dict] = {}  # session_id → TTFT of the last streamed turn (`_ttft`)
        self.harness_filler = optional_env("HARNESS_FILLER", "1") != "0"  # harness-side "let me check" (prompts.FILLER_LINES)
        self._filler_i: dict[str, int] = {}  # session_id → fillers said so far (rotation)
        self._meters: dict[str, UsageMeter] = {}  # session_id → LLM token usage per role (`usage`)
        self.step_sinks: dict[str, Callable[[str, dict], None]] = {}  # session_id → fn(node, update) per graph step (test console)
        # baseline_no_memory never sees memory__search either.
        # callbacks: Google Calendar hooks (gateway only, `core.integrations.calendar_sync.CallbackHooks`); None in eval
        tools = list(tools) if tools is not None else build_tools(self.mcp, memory=with_memory_server and memory_enabled,
                                                                  callbacks=callbacks)
        parts = dict(model=model, tools=tools, checkpointer=db.checkpointer, crm=self.crm, decider=decider,
                     retriever=retriever, brief_tools=self.btc_tools, client=self.mcp, judge=self._judge)
        self.graph = build_graph(**parts)
        self._copilot_parts, self._copilot_graph = parts, None  # built on the first copilot turn
        self._copilot_busy: set[str] = set()  # sessions with a copilot step running
        # baseline_no_memory: no long-term memory in the context; graph and state are unchanged.
        memory = MemoryProxy(self.mcp) if with_memory_server else db.long_term_memory
        self.context = CallContext(long_term_memory=memory if memory_enabled else None)

    def close(self) -> None:
        """Close the MCP sessions (stops server subprocesses started for this agent)."""
        self.mcp.close()

    @staticmethod
    def _config(session_id: str) -> dict:
        return {"configurable": {"thread_id": session_id}}

    def _meter(self, session_id: str) -> UsageMeter:
        return self._meters.setdefault(session_id, UsageMeter())

    def usage(self, session_id: str) -> dict[str, dict]:
        """LLM tokens of the session so far, per role: {"agent" | "decider" | "observer" | "extractor": {"input",
        "output", "cached", "calls"}}. Covers drafts and regenerations; the Jev judge API is not a token model."""
        return self._meter(session_id).snapshot()

    def forget_usage(self, session_id: str) -> None:
        """Drop the session's meter once its usage was stored (a long-running gateway keeps no per-call state)."""
        self._meters.pop(session_id, None)

    async def tool_outcome(self, session_id: str) -> dict:
        """What the call's tool results settle so far, for any caller (also new or unconfirmed ones, which
        `end_call` does not write): {"outcome": chot_don | hen_goi_lai | chuyen_may | None, "handoff": bool,
        "handoff_reason": BTC `escalation_reason` enum of the last handoff (anything else → "khac") or None}.
        Same priority as `consolidate`."""
        values = (await self.graph.aget_state(self._config(session_id))).values
        events = tool_events(values.get("messages", []), values.get("on") or "")
        handoffs = [e for e in events if e.type == "handoff"]
        reason = handoffs[-1].payload.get("reason") if handoffs else None
        return {"outcome": outcome_from_tools(events), "handoff": bool(handoffs),
                "handoff_reason": (reason if reason in HANDOFF_REASONS else "khac") if handoffs else None}

    @step("call.start")
    async def start_call(self, session_id: str, identity: dict, on: str, channel: str | None = None) -> dict:
        """Open a call: resolve the customer, build the Call Brief, store both in the call state.

        Returns the Call Brief ({} when memory is off or the caller is not a known customer).
        A session that already has a customer is continued as is.
        """
        started = time.perf_counter()
        config = self._config(session_id)
        values = (await self.graph.aget_state(config)).values
        if values.get("customer"):
            return values.get("brief") or {}
        customer = resolve(identity, self.crm)
        memory = self.context.long_term_memory
        brief = {}
        if memory and new_caller(customer) and customer.get("phone"):  # called before from this phone: their memory
            known_id = await memory.new_customer_id(customer["phone"])
            if known_id:
                customer = {**customer, "customer_id": known_id, "status": "known", "provisional": False}
        if memory and customer["status"] == "known":
            brief = await build_brief(memory, customer, on, self.btc_tools, started=started)
        values = {"on": on, "identity": identity, "channel": channel or channel_of(identity),
                  "customer": customer, "slots": {}, "brief": brief}
        await self.graph.aupdate_state(config, values, as_node=START)
        return brief

    async def respond(self, session_id: str, text: str) -> str:
        """Run one turn (customer text → agent ⇄ tools) and return the final agent reply (after the guard)."""
        async for _ in self.respond_stream(session_id, text):
            pass
        values = (await self.graph.aget_state(self._config(session_id))).values
        messages = values.get("messages", [])
        return pii.speak(messages[-1].text, values.get("pii")) if messages else ""  # the address, not "[ADDRESS_1]"

    @stream_step("turn")
    async def respond_stream(self, session_id: str, text: str):
        """Run one turn and yield the reply as it is generated (`_stream`); traced as the `turn` run of the call's
        thread: input the customer text, output what they heard (harness filler / closing opener + reply)."""
        async for piece in self._stream(session_id, text):
            yield piece
    async def _stream(self, session_id: str, text: str):
        """Run one turn and yield the reply as it is generated (TTFT = first chunk).

        Tokens of the customer-facing model calls (tag "reply") are forwarded as they arrive, with the guard
        rules re-run at every sentence end on the text so far. A sentence that fails (ungrounded amount,
        human claim, internal data) stops the stream; the graph's guard then regenerates or falls back, and the
        final reply is sent after a newline (the customer keeps what was already said, like on a real call).
        The draft of the `turn` node is not streamed when the identity decider may change the prompt and drop it.
        If the turn crashes, its partial messages are dropped and a fixed apology is stored and yielded.
        """
        config = self._config(session_id)
        await self._join(session_id)
        state = (await self.graph.aget_state(config)).values
        # Redacted before the checkpoint: raw phones / CCCD never reach it (perceive runs after the input is saved).
        # An empty text is the closing turn (BTC 11/2026): the model gets `CLOSING_CUE`, the trace keeps "".
        # Normalized first, then redacted: a phone said in words becomes digits and gets masked too.
        normalized = normalize_text(text) if text.strip() else CLOSING_CUE  # `perceive` repeats it (idempotent)
        masked, vault = pii.redact(normalized, state.get("pii"))
        turn = {"messages": [HumanMessage(masked)], "pii": vault}
        draft_safe = not self._decider_runs(state, masked, vault)
        # What the guard may treat as a source: earlier turns + this customer turn + tool results as they come.
        history = [*state.get("messages", []), HumanMessage(masked)]
        brief, docs = state.get("brief"), state.get("docs") or []
        extra = guard.extra_of(brief, docs_block(docs))
        # A sentence is held in `pending` until it ends and passes the guard rules, then sent; a failing
        # sentence is never sent (the graph's guard regenerates / falls back and the final reply follows).
        # A turn can produce several messages (a short "let me check" before a tool call, then the answer):
        # `sent_by_msg` keeps what was sent for each message so the end of the turn sends only what is missing.
        sent, pending, cut, current = "", "", False, None
        # A sentence whose only finding Jev decides (`JUDGED_KINDS`, verify mode "on") is held, not cut: nothing more
        # is streamed and the graph's guard (rule + Jev) settles it; the end of the turn sends what it kept.
        hold, judged = False, self._judge.verify_mode == "on"
        sent_by_msg: dict[str, str] = {}
        started, first_at = time.perf_counter(), {}  # message id → seconds when its first sentence was sent
        turn_run = get_current_run_tree()  # the `turn` run (LangSmith), parent of this turn's observe step
        # One "let me check" per turn: once one was said before a tool call, a later message's short opening
        # sentence (no number) is held until we know whether that message also calls a tool (then it is dropped).
        tool_ids: set[str] = set()  # messages seen carrying tool calls
        filler_said, held = False, {}  # message id → held text
        # Harness-side "let me check": said at once when the customer's turn calls for a tool (price, stock,
        # order...). The model's own filler is then dropped (a tool-calling message after a filler); a reply that
        # needs no tool follows the filler after a short hold. Off for the closing turn.
        harness_said = False  # the first model words after a harness filler lose their "Dạ" / "Vâng" (`after_filler`)
        if self.harness_filler and text.strip() and tool_cue(masked):
            filler = self._next_filler(session_id, filler_topic(masked))
            sent, filler_said, harness_said = filler, True, True
            first_at["harness"] = time.perf_counter() - started
            yield filler
        # Closing turn (the customer said nothing): "Dạ, " at once, the model's reply follows without its own "Dạ".
        opened = opener_said = bool(self.harness_filler and not text.strip())
        if opened:
            sent = CLOSING_OPENER
            first_at["opener"] = time.perf_counter() - started
            yield CLOSING_OPENER
        try:
            run = {**config, "callbacks": [self._meter(session_id)]}  # agent + decider tokens (tags pick the role)
            async for mode, data in self.graph.astream(turn, run, context=self.context,
                                                      stream_mode=["updates", "messages"]):
                if mode == "updates":
                    for node, update in (data or {}).items():
                        update = update or {}
                        sink = self.step_sinks.get(session_id)
                        if sink is not None:
                            sink(node, update)
                        if node == "tools":
                            history += update.get("messages", [])
                        if update.get("docs") is not None:
                            docs = update["docs"]
                        if update.get("brief") is not None:
                            brief = update["brief"]  # customer identified mid-call: new brief is a source
                        extra = guard.extra_of(brief, docs_block(docs))
                        if node == "guard" and update.get("guard_note"):
                            cut = True  # the graph withdrew the reply being streamed
                    continue
                chunk, meta = data
                if cut or "reply" not in (meta.get("tags") or []) or not isinstance(chunk, AIMessageChunk):
                    continue
                if chunk.tool_call_chunks:
                    tool_ids.add(chunk.id)
                    filler_said = filler_said or bool(sent_by_msg.get(chunk.id))
                    held.pop(chunk.id, None)  # a second "let me check": never said
                    if self.harness_filler and not sent:  # the model went straight to a tool: "let me check" now
                        tool = chunk.tool_call_chunks[0].get("name")
                        filler = self._next_filler(session_id, filler_topic(masked if text.strip() else "", tool))
                        sent, filler_said, harness_said = filler, True, True
                        first_at["harness"] = time.perf_counter() - started
                        yield filler
                if not chunk.text or (meta.get("langgraph_node") == "turn" and not draft_safe):
                    continue
                pieces: list[tuple[str, str]] = []  # (message id, text) ready to check and send
                if chunk.id != current:
                    if current is not None and (pending.strip() or current in held):
                        pieces.append((current, pending))  # previous message is complete (e.g. before a tool call)
                    current, pending = chunk.id, ""
                pending += chunk.text
                end = _sentence_end(pending, 0)
                if end is not None:
                    pieces.append((current, pending[:end]))
                    pending = pending[end:]
                for msg_id, ready in pieces:
                    if hold:
                        break
                    if filler_said and not sent_by_msg.get(msg_id):  # first words of a message after the filler
                        if msg_id in tool_ids and len((held.get(msg_id, "") + ready).split()) <= HOLD_MAX_WORDS \
                                and not re.search(r"\d", held.get(msg_id, "") + ready):
                            held.pop(msg_id, None)
                            continue  # a second short "let me check" before another tool call: dropped
                        if msg_id in tool_ids:
                            ready = held.pop(msg_id, "") + ready  # substantive text before a tool call: said
                        ready = held.pop(msg_id, "") + ready
                        complete = msg_id != current  # the next message started
                        if not complete and len(ready.split()) <= HOLD_MAX_WORDS and not re.search(r"\d", ready):
                            held[msg_id] = ready
                            continue
                    if opened:  # first model words after the closing "Dạ, "
                        ready, opened = after_opener(ready), False
                    if harness_said and not sent_by_msg:
                        ready = after_filler(ready)
                    if not ready.strip():
                        continue
                    found = guard.problems(guard.mask_output(sent + ready), history, extra, (brief or {}).get("must_not_ask"))
                    if judged and not found and guard.risky(ready):
                        hold, pending = True, ""  # Jev reads it in the guard node before it is said
                        break
                    if found and judged and set(found) <= set(JUDGED_KINDS):
                        hold, pending = True, ""
                        break
                    if found:
                        cut, pending = True, ""
                        break
                    ready = guard.mask_output(ready)
                    if sent and not sent_by_msg.get(msg_id) and not sent[-1].isspace() and not ready[:1].isspace():
                        ready = " " + ready  # first sentence of a new message
                    sent_by_msg[msg_id] = sent_by_msg.get(msg_id, "") + ready
                    first_at.setdefault(msg_id, time.perf_counter() - started)
                    filler_said = filler_said or msg_id in tool_ids
                    sent += ready
                    yield pii.speak(ready, vault)  # the customer hears the address, not "[ADDRESS_1]"
        except ProviderUnavailable:
            raise
        except Exception as exc:
            log.warning("turn failed: %s", type(exc).__name__)
            yield await self._recover(config)
            return
        values = (await self.graph.aget_state(config)).values
        last = values["messages"][-1] if values.get("messages") else None
        final = last.text if last is not None else ""
        # after the closing "Dạ, " the streamed text lost the model's own "Dạ": compare and send without it
        # (dev J069: the whole reply was sent again on a new line because "Dạ anh…" did not start with "anh…")
        if final and opener_said and not cut:
            final = after_opener(final)
        # same for the filler: only when the final message holds the first model words heard (or none were)
        if final and harness_said and next(iter(sent_by_msg), getattr(last, "id", None)) == getattr(last, "id", None):
            final = after_filler(final)
        already = sent_by_msg.get(getattr(last, "id", None), "").strip()
        if final and not cut and final.startswith(already):
            rest = final[len(already):]  # the unsent end of the final message
            if rest and sent and not already and not sent[-1].isspace() and not rest[:1].isspace():
                rest = " " + rest
        else:
            rest = ("\n" if sent else "") + final  # withdrawn after streaming began: the replacement on a new line
        if rest:
            first_at.setdefault(getattr(last, "id", None), time.perf_counter() - started)
            yield pii.speak(rest, values.get("pii") or vault)
        self.stream_stats[session_id] = self._ttft(values.get("messages", []), first_at)
        self._raise_issues(session_id, text, sent + rest, values)
        self._pending[session_id] = asyncio.create_task(self._observe(config, values, turn_run))

    @staticmethod
    def _raise_issues(session_id: str, text: str, heard: str, values: dict) -> None:
        """C.5 ticket for a turn whose order was refused twice (core/backoffice/improve/feedback/issues.py); never fails the turn."""
        try:
            turn = sum(isinstance(m, HumanMessage) for m in values.get("messages", []))
            addresses = tuple(v for t, v in (values.get("pii") or {}).items() if t.startswith("[ADDRESS_"))
            said = "" if text.startswith("[Hệ thống:") else text
            blocked = verify_block_issue(session_id, turn, said, heard, values.get("guard_events") or [], addresses)
            if blocked:
                append_issue(blocked)
            issue = block_final_issue(session_id, turn, said, heard, values.get("judge_events") or [], addresses)
            if issue:
                append_issue(issue)
                log.info("C.5 issue %s raised (%s)", issue["id"], issue["source"])
        except Exception as exc:
            log.warning("C.5 issue not written: %s", type(exc).__name__)

    @staticmethod
    def _ttft(messages: list, first_at: dict) -> dict:
        """TTFT of the turn, measured at the harness boundary (ms): `ttft_ms` = first sentence the customer heard
        (may be the short "let me check" said before a tool call); `ttft_content_ms` = first sentence of a reply
        written after the tool results (a message without tool calls)."""
        tool_msgs = {m.id for m in messages if isinstance(m, AIMessage) and m.tool_calls}
        heard = [t for t in first_at.values() if t is not None]
        content = [t for mid, t in first_at.items() if mid not in tool_msgs and mid not in ("harness", "opener") and t is not None]
        ms = lambda xs: round(min(xs) * 1000) if xs else None  # noqa: E731
        pre = "harness" if "harness" in first_at else bool(set(first_at) & tool_msgs)
        return {"ttft_ms": ms(heard), "ttft_content_ms": ms(content), "pre_tool_sentence": pre}

    def _next_filler(self, session_id: str, topic: str) -> str:
        """The next "let me check" sentence for `topic` (one counter per session: never the same line twice in a row)."""
        i = self._filler_i.get(session_id, 0)
        self._filler_i[session_id] = i + 1
        lines = FILLER_LINES[topic]
        return lines[i % len(lines)]

    @staticmethod
    def _decider_runs(state: dict, masked: str, vault: dict) -> bool:
        """Whether `identify_turn` will consult the decider on this turn (then the draft may be dropped)."""
        customer = state.get("customer")
        if not customer:
            return False
        n = sum(isinstance(m, HumanMessage) for m in state.get("messages", [])) + 1
        phones = phones_in(masked, vault)
        return bool(questions_for(mark_asked(customer, n), len(phones), asking_due(customer, n)))

    async def _join(self, session_id: str) -> None:
        """Wait for the observe step of the previous turn, so turn notes are written in order."""
        task = self._pending.pop(session_id, None)
        if task is not None:
            try:
                await task
            except Exception as exc:  # never fails the call
                log.warning("observe failed: %s", type(exc).__name__)

    async def _observe(self, config: dict, values: dict, parent=None) -> None:
        """Extract the last turn into `turn_notes` (`turn.observe` run of the call's thread)."""
        await self._observe_turn(config["configurable"]["thread_id"], config, values, ls_parent=parent)

    @step("turn.observe", drop=("config", "values"))
    async def _observe_turn(self, session_id: str, config: dict, values: dict) -> dict:
        """Turn notes and Jev verify of the last turn; an address said by the customer goes into the vault."""
        n, turn = turn_messages(values.get("messages", []))
        if not n:
            return {}
        messages = values.get("messages", [])
        note = await observe_turn(self._observer, n, turn, values.get("brief"), on=values.get("on"),
                                  focus_sku=focus_sku_of(messages, values.get("brief")),
                                  products=call_products(messages, values.get("brief")))
        update: dict = {}
        address = note.facts.get("address")
        if address and pii.not_an_address(pii.restore(address, values.get("pii") or {})):
            note.facts.pop("address")  # a phone read as an address is never stored (dev J018)
            address = None
        if address and not address.startswith("[ADDRESS_"):  # into the vault before anything else sees the turn
            vault, token = pii.add(values.get("pii"), "ADDRESS", address)
            note.facts["address"] = token
            update["pii"] = vault
            update["messages"] = [m.model_copy(update={"content": m.text.replace(address, token)})
                                  for m in turn if isinstance(m, (HumanMessage, AIMessage)) and address in m.text]
            masked = {m.id: m.text.replace(address, token) for m in update["messages"]}
            messages = [m.model_copy(update={"content": masked[m.id]}) if m.id in masked else m for m in messages]
            turn = messages[len(messages) - len(turn):]
        if self._judge.enabled:
            state = verify_state(messages, turn, docs_block(values.get("docs") or []), values.get("version_note") or "",
                                 values.get("brief"))
            if state:
                note.judge = await self._judge.verify(state)
                decision = note.judge.get("decision") or {}
                if decision.get("action") in ("flag", "regenerate"):  # mode on: the reply is already out, so a flag
                    # for QA next to the layer-1 events; a real regenerate needs the synchronous path (spec step 4)
                    update["guard_events"] = [*(values.get("guard_events") or []),
                                              {"kinds": [f"judge:{f}" for f in decision["findings"]], "removed": "",
                                               "action": "flag", "risk": decision.get("risk")}]
        self._meter(session_id).record("observer", note.usage)
        update["turn_notes"] = {str(n): note.to_dict()}
        await self.graph.aupdate_state(config, update, as_node="guard")
        return {"turn": n, "note": update["turn_notes"][str(n)], "guard_events": update.get("guard_events")}

    async def _recover(self, config: dict) -> str:
        """Drop what the failed turn wrote after the customer message, then add the fallback reply."""
        messages = (await self.graph.aget_state(config)).values.get("messages", [])
        last_human = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1)
        again = any(is_fallback(m) for m in messages)
        reply = AIMessage(guard.FALLBACK_LLM_AGAIN if again else guard.FALLBACK_LLM,
                          response_metadata={"fallback": "turn_error"})
        drop = [RemoveMessage(id=m.id) for m in messages[last_human + 1:]]
        await self.graph.aupdate_state(config, {"messages": [*drop, reply], "guard_note": ""}, as_node="guard")
        return reply.text

    async def cut_reply(self, session_id: str, heard: str) -> str:
        """The customer interrupted: keep only the part of the last reply they heard (voice barge-in). Nothing heard →
        a short marker, so the history never claims they were told something. The observe step runs again on the cut
        text, so questions, claims and facts used match what was heard. Returns the stored text."""
        await self._join(session_id)
        values = await self._values(session_id)
        last = (values.get("messages") or [None])[-1]
        if not isinstance(last, AIMessage) or last.tool_calls or copilot.is_draft(last):
            return ""
        full = pii.speak(last.text, values.get("pii"))
        # after a harness filler the customer heard the reply without its "Dạ" / "Vâng" (`heard` leaves the filler out)
        if not heard.lstrip().lower().startswith(("dạ", "vâng")):
            full = after_filler(full)
        keep = heard_prefix(full, heard)
        if keep == full.strip():
            return last.text  # heard it all: nothing was interrupted
        text, _ = pii.redact(keep, values.get("pii"))
        stored = f"{text} {INTERRUPTED}" if text else INTERRUPTED
        meta = {**last.response_metadata, "interrupted": True}
        config = self._config(session_id)
        await self.graph.aupdate_state(config, {"messages": [last.model_copy(update={"content": stored, "response_metadata": meta})]},
                                       as_node="guard")
        self._pending[session_id] = asyncio.create_task(self._observe(config, await self._values(session_id)))
        return stored

    # --- copilot (C.6): the agent drafts, a staff member sends (core/agent/copilot.py) -------------------------------

    @property
    def copilot_graph(self):
        """The call graph with the `confirm` node; same checkpointer and threads as `graph`."""
        if self._copilot_graph is None:
            self._copilot_graph = build_graph(**self._copilot_parts, copilot=True)
        return self._copilot_graph

    async def _values(self, session_id: str) -> dict:
        return (await self.graph.aget_state(self._config(session_id))).values

    @asynccontextmanager
    async def _copilot_step(self, session_id: str):
        if session_id in self._copilot_busy:
            raise CopilotError("busy")
        self._copilot_busy.add(session_id)
        try:
            yield
        finally:
            self._copilot_busy.discard(session_id)

    async def pending(self, session_id: str) -> dict | None:
        """The open copilot turn: a draft reply, a write tool to approve, or nothing drafted (`copilot.pending_of`)."""
        return copilot.pending_of(await self._values(session_id))

    async def suggest(self, session_id: str, text: str) -> dict:
        """Run one customer turn up to a draft reply or a write tool to approve; nothing reaches the customer."""
        async with self._copilot_step(session_id):
            await self._join(session_id)
            state = await self._values(session_id)
            if copilot.pending_of(state):
                raise CopilotError("draft_pending")
            masked, vault = pii.redact(normalize_text(text), state.get("pii"))
            return await self._draft(session_id, {"messages": [HumanMessage(masked)], "pii": vault})

    async def decide(self, session_id: str, approve: bool, reason: str = "",
                     edits: dict[str, dict[str, str]] | None = None) -> dict:
        """Approve or refuse the paused write tool; the turn goes on to the next draft (or the next paused tool).
        `edits` {call id: {argument: value}}: what the staff member changed on the card before approving."""
        async with self._copilot_step(session_id):
            state = await self._values(session_id)
            view = copilot.pending_of(state) or {}
            if view.get("kind") != "action":
                raise CopilotError("not_an_action")
            try:
                changed = copilot.read_edits(view, edits or {}, state.get("pii"), state.get("on")) if approve else {}
            except ValueError as exc:
                raise CopilotError("bad_edit", str(exc)) from exc
            return await self._draft(session_id, Command(resume={"approve": approve, "reason": reason, "edits": changed}))

    async def revise(self, session_id: str, text: str, hint: str = "") -> dict:
        """Edit the sentence the staff member is typing: no `hint` → fix what `check_reply` finds wrong with it, else only
        change its tone. One model call without tools (a second one when the first did not hold); the open turn, its draft
        and the history stay as they are. Returns {"text", "findings"} of the edited sentence."""
        async with self._copilot_step(session_id):
            values = await self._values(session_id)
            if copilot.pending_of(values) is None:
                raise CopilotError("no_open_turn")
            findings = self._check_reply(text, values)
            if not hint and not findings:
                raise CopilotError("nothing_to_fix")
            masked, vault = pii.redact(guard.mask_output(text.strip()), values.get("pii"))
            history = copilot.before_reply(values.get("messages", []))
            model = (self._copilot_parts["model"] or build_model()).with_config(tags=["reply"], callbacks=[self._meter(session_id)])
            had = {f["kind"] for f in findings if f["severity"] == "error"}
            who = values.get("customer") or {}
            name = " ".join([who.get("honorific") or "", *(who.get("name") or "").split()[-1:]]).strip()
            todo, retry, best = ([] if hint else findings), "", None
            for _ in range(2):
                prompt = copilot.revise_messages(masked, history, self._docs_text(values), todo, hint, retry, name)
                try:
                    reply = await asyncio.wait_for(model.ainvoke(prompt), REVISE_TIMEOUT_S)
                except Exception as exc:
                    log.warning("copilot revise failed: %s", type(exc).__name__)
                    break
                said = pii.speak(reply.text.strip().strip('"“”'), vault)
                for token, value in vault.items():  # a phone the staff member typed goes back as typed
                    said = said if token in text else said.replace(token, value)
                said = guard.mask_output(said).strip()
                if not said:
                    continue
                found = self._check_reply(said, values)
                if hint:
                    new = {f["kind"] for f in found if f["severity"] == "error"} - had
                    if not new and copilot.kept_numbers(text, said):
                        return {"text": said, "findings": found}
                    retry = "câu sửa phải giữ đúng mọi con số của câu cũ và không hứa thêm điều gì."
                    continue
                if best is None or len(found) < len(best["findings"]):
                    best = {"text": said, "findings": found}
                if not found:
                    return best
                todo, retry = found, f"câu \"{pii.redact(said, vault)[0]}\" vẫn sai như trên."
            if best is None or len(best["findings"]) >= len(findings):
                raise CopilotError("edit_failed")
            return best

    async def rewrite(self, session_id: str, hint: str) -> dict:
        """Another draft for the same turn, written with the staff member's hint (or again after a failed draft)."""
        async with self._copilot_step(session_id):
            state = await self._values(session_id)
            kind = (copilot.pending_of(state) or {}).get("kind")
            if kind not in ("reply", "empty"):
                raise CopilotError("no_draft" if kind else "no_open_turn")
            drop = [RemoveMessage(id=state["messages"][-1].id)] if kind == "reply" else []
            # as the guard node with a note: the graph goes on at `agent`, like a guard regeneration
            await self.copilot_graph.aupdate_state(self._config(session_id), {
                "messages": drop, "guard_note": COPILOT_HINT.format(hint=hint.strip() or "viết lại cho tự nhiên hơn"),
            }, as_node="guard")
            return await self._draft(session_id, None)

    async def _draft(self, session_id: str, entry) -> dict:
        """Run the copilot graph from `entry` and mark the reply it ends on as pending. A failed run leaves the open
        turn without a draft: the staff member writes it."""
        config = self._config(session_id)
        error = None
        try:
            await self.copilot_graph.ainvoke(entry, {**config, "callbacks": [self._meter(session_id)]}, context=self.context)
        except Exception as exc:
            log.warning("copilot draft failed: %s", type(exc).__name__)
            error = type(exc).__name__
        messages = (await self._values(session_id)).get("messages", [])
        last = messages[-1] if messages else None
        if error and isinstance(last, AIMessage):  # a half-done step: no draft, the turn stays open
            await self.copilot_graph.aupdate_state(config, {"messages": [RemoveMessage(id=last.id)], "guard_note": ""}, as_node="guard")
        elif isinstance(last, AIMessage) and not last.tool_calls:
            meta = {**last.response_metadata, **copilot.PENDING}
            await self.copilot_graph.aupdate_state(config, {"messages": [last.model_copy(update={"response_metadata": meta})]},
                                                   as_node="guard")
        return {**((await self.pending(session_id)) or {}), "error": error}

    async def check_reply(self, session_id: str, text: str) -> list[dict]:
        """Guard and policy findings of `text` as the reply of the open turn (`copilot.findings_of`); no model call."""
        return self._check_reply(text, await self._values(session_id))

    @staticmethod
    def _docs_text(values: dict) -> str:
        return docs_block(values.get("docs") or []) + "\n" + (values.get("version_note") or "")

    @classmethod
    def _check_reply(cls, text: str, values: dict) -> list[dict]:
        return copilot.findings_of(text, copilot.before_reply(values.get("messages", [])), values.get("brief") or {},
                                   cls._docs_text(values), values.get("on"))

    async def send_reply(self, session_id: str, text: str, author: str | None = None) -> dict:
        """Close the open turn with what the staff member sends: the draft as it is, edited, or their own words.
        Returns {"text" (what the customer gets), "suggested", "edited"}. The observe step runs on the sent text."""
        async with self._copilot_step(session_id):
            config = self._config(session_id)
            values = await self._values(session_id)
            view = copilot.pending_of(values)
            if view is None:
                raise CopilotError("no_open_turn")
            messages = values["messages"]
            said = guard.mask_output(text.strip())
            edited = said != guard.mask_output(view["text"]).strip()
            stored, vault = pii.redact(said, values.get("pii"))
            meta = {"copilot": "sent", **({"author": copilot.STAFF, "staff": author} if edited else {})}
            last = messages[-1]
            changes: list = list(copilot.quiet_tool_messages(turn_messages(copilot.before_reply(messages))[1]))
            if view["kind"] == "reply":
                changes.append(AIMessage(stored, id=last.id, response_metadata=meta,
                                         usage_metadata=last.usage_metadata))
            else:
                if view["kind"] == "action":  # their own words instead of the proposed action
                    changes.append(RemoveMessage(id=last.id))
                changes.append(AIMessage(stored, response_metadata=meta))
            await self.copilot_graph.aupdate_state(config, {"messages": changes, "pii": vault, "guard_note": ""}, as_node="guard")
            values = await self._values(session_id)
            self.stream_stats.pop(session_id, None)  # no TTFT: nothing was streamed to the customer
            self._raise_issues(session_id, view["customer_text"], said, values)
            self._pending[session_id] = asyncio.create_task(self._observe(config, values))
            return {"text": said, "suggested": view["text"], "edited": edited}

    async def _drop_draft(self, session_id: str) -> None:
        """Remove an unsent draft (or an unapproved tool call) before the call ends; run tools keep their results."""
        messages = (await self._values(session_id)).get("messages") or []
        if messages and copilot.is_draft(messages[-1]):
            await self.copilot_graph.aupdate_state(self._config(session_id), {
                "messages": [RemoveMessage(id=messages[-1].id)], "guard_note": ""}, as_node="guard")

    async def end_call(self, session_id: str) -> ConsolidateResult:
        """Close a call: write it into long-term memory. The call state is kept in the checkpoint.

        Truthy when memory was changed: the call was written (memory on, known customer, first end_call of
        the session), or the customer's memory was deleted after a confirmed request (QT-06).
        `result.writes` is the BTC `memory_writes` list of the call.
        """
        await self._join(session_id)
        await self._drop_draft(session_id)
        memory = self.context.long_term_memory
        values = (await self.graph.aget_state(self._config(session_id))).values
        if not memory or not values.get("customer"):
            return ConsolidateResult()
        call = dict(session_id=session_id, customer=values["customer"],
                    channel=values.get("channel") or channel_of(values.get("identity") or {}), on=values["on"],
                    messages=values.get("messages", []), turn_notes=values.get("turn_notes"), vault=values.get("pii"))
        # The extractor LLM runs here, with the runtime's `extractor` model; the writer (mcp-memory or in-process)
        # only stores what it gets.
        self._extractor = self._extractor or build_model()
        extracted = None
        if isinstance(memory, MemoryProxy):
            try:
                extracted = extracted_to_dict(await extract_call(memory, self._extractor, session_id=session_id,
                                                                 customer=call["customer"], messages=call["messages"]))
                result = await memory.consolidate(**call, extracted=extracted)
            except Exception as exc:  # server down / timeout: keep the call for `python -m core.memory.sweep --pending`
                log.warning("end_call: memory server failed (%s: %s); queued in %s", type(exc).__name__, str(exc)[:300], PENDING_FILE)
                queue_pending({**call, "extracted": extracted})
                return ConsolidateResult(open_questions_status="error")
        else:
            extracted = await extract_call(memory, self._extractor, session_id=session_id, customer=call["customer"],
                                           messages=call["messages"])
            result = await consolidate(memory, **call, extracted=extracted)
        self._meter(session_id).record("extractor", result.usage)
        return result

    async def turn_notes(self, session_id: str) -> dict:
        """Turn notes of a session (after the last observe step finished)."""
        await self._join(session_id)
        return (await self.graph.aget_state(self._config(session_id))).values.get("turn_notes") or {}
