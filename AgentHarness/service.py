"""Run one request, cache its result, then record diagnostics."""

from __future__ import annotations

import asyncio
import hashlib
import json
import warnings
from pathlib import Path
from uuid import uuid4

from jsonschema import ValidationError as SchemaValidationError
from langchain_core.messages import AIMessage, HumanMessage

from AgentHarness.briefs import build_brief
from AgentHarness.contracts.models import ChatRequest, ChatResponse, RequestConflict
from AgentHarness.contracts.validation import validate_btc
from AgentHarness.graph.agent import build_agent
from AgentHarness.graph.builder import build_graph
from AgentHarness.graph.context import (
    Dependencies,
    EventSink,
    SessionRuntime,
    TurnContext,
)
from AgentHarness.graph.nodes.write_memory import write_memory
from AgentHarness.graph.nodes.write_trace import write_trace
from AgentHarness.graph.prompts import PROMPT_VERSION
from AgentHarness.graph.state import HarnessState, new_turn
from AgentHarness.graph.utils import now
from AgentHarness.guardrails import FALLBACK, clean, redact
from AgentHarness.memory.models import MemoryEndResult
from AgentHarness.tools.policy import ToolExecutor

RECOVERY_MEMORY_TIMEOUT_SECONDS = 0.1


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class HarnessService:
    def __init__(
        self,
        llm,
        tools,
        memory,
        rag,
        output_dir="outputs/harness",
        deadline=30,
        max_rounds=3,
    ):
        if deadline <= 0 or max_rounds <= 0:
            raise ValueError("deadline and max_rounds must be positive")
        self.llm, self.tools, self.memory, self.rag = llm, tools, memory, rag
        self.output_dir = Path(output_dir)
        self.deadline, self.max_rounds = deadline, max_rounds
        self.run_id = str(uuid4())
        self.graph = build_graph()
        self.sessions: dict[str, SessionRuntime] = {}
        self.cache: dict[str, tuple[str, ChatResponse]] = {}
        self.locks: dict[str, asyncio.Lock] = {}
        self.request_locks: dict[str, asyncio.Lock] = {}
        self.closed_sessions: set[str] = set()

    async def initialize(self):
        model = self.llm.client
        agent, self.llm_tools = await build_agent(model, self.tools)
        self.deps = Dependencies(
            model=model,
            tools=self.tools,
            memory=self.memory,
            rag=self.rag,
            executor=ToolExecutor(self.tools),
            agent=agent,
            run_id=self.run_id,
            max_rounds=self.max_rounds,
        )

    async def chat(
        self, request: ChatRequest, emit: EventSink | None = None
    ) -> ChatResponse:
        fingerprint = _fingerprint(request.model_dump_json())
        async with self.request_locks.setdefault(request.request_id, asyncio.Lock()):
            response = self._cached_response(request.request_id, fingerprint)
            if response is None:
                async with self.locks.setdefault(request.session_id, asyncio.Lock()):
                    ctx = self._start_turn(request, emit)
                    state = await self._run_turn(ctx)
                    response = self._make_response(state, ctx)
                    # Business execution is complete before optional file I/O.
                    self.cache[request.request_id] = (
                        fingerprint,
                        response.model_copy(deep=True),
                    )
                    self._record_turn(state, ctx)
            if emit:
                await emit({"event": "answer", "data": {"text": response.answer}})
            return response

    def _cached_response(
        self, request_id: str, fingerprint: str
    ) -> ChatResponse | None:
        cached = self.cache.get(request_id)
        if cached is None:
            return None
        previous_fingerprint, response = cached
        if previous_fingerprint != fingerprint:
            raise RequestConflict("request_id reused with different content")
        return response.model_copy(deep=True)

    def _start_turn(self, request: ChatRequest, emit: EventSink | None) -> TurnContext:
        if request.session_id in self.closed_sessions:
            raise RequestConflict("session is closed")
        binding = _fingerprint(
            f"{request.channel}:{request.channel_identity}:{request.config}"
        )
        session = self.sessions.setdefault(request.session_id, SessionRuntime(binding))
        if session.binding != binding:
            raise RequestConflict("session identity/config cannot change")
        session.turn += 1
        session.force_readback = ""
        return TurnContext(request, self.deps, session, emit=emit)

    async def _run_turn(self, ctx: TurnContext) -> HarnessState:
        initial = new_turn(ctx.request.request_id, ctx.request.session_id)
        config = {
            "configurable": {"thread_id": ctx.request.session_id},
            "recursion_limit": 40,
        }
        try:
            state = await asyncio.wait_for(
                self.graph.ainvoke(initial, config=config, context=ctx),
                self.deadline,
            )
            validate_btc(state["call_brief"], "call_brief.schema.json")
            validate_btc(state["trace"], "trace_log.schema.json")
            return state
        except Exception as exc:
            return await self._recover(initial, ctx, config, exc)

    async def _recover(
        self, initial: HarnessState, ctx: TurnContext, config: dict, exc: Exception
    ) -> HarnessState:
        """Finalize locally; never replay tools or wait indefinitely for memory."""
        snapshot = await self.graph.aget_state(config)
        state = self._failure_state(initial, snapshot.values, ctx, exc)
        await self._write_failure_memory(state, ctx)
        state.update(await write_trace(state, ctx))
        await self.graph.aupdate_state(
            config,
            {
                **{key: value for key, value in state.items() if key != "messages"},
                "messages": [
                    HumanMessage(
                        content=state["text"], id=ctx.request.request_id + ":input"
                    ),
                    AIMessage(content=FALLBACK, id=ctx.request.request_id + ":answer"),
                ],
            },
            as_node="write_trace",
        )
        return state

    def _failure_state(
        self, initial: HarnessState, checkpoint: dict, ctx: TurnContext, exc: Exception
    ) -> HarnessState:
        state = {**initial, "messages": checkpoint.get("messages", [])}
        if checkpoint.get("request_id") == ctx.request.request_id:
            state.update(checkpoint)
        state.update(
            text=state.get("text") or redact(ctx.request.text),
            answer=FALLBACK,
            draft=FALLBACK,
            status="fallback",
            errors=state.get("errors", []) + ["turn_failed:" + type(exc).__name__],
        )
        state["tool_calls"] = list(state.get("tool_calls", []))
        for evidence in [
            *ctx.recovery_snapshot.get("tool_calls", []),
            *ctx.completed_tools,
        ]:
            if evidence not in state["tool_calls"]:
                state["tool_calls"].append(evidence)
        for key in ("rag", "tool_rounds", "model_calls"):
            if key in ctx.recovery_snapshot:
                state[key] = ctx.recovery_snapshot[key]
        state["errors"].extend(ctx.recovery_snapshot.get("errors", []))
        ctx.customer_id = ctx.customer_id or "unresolved"
        try:
            validate_btc(state["call_brief"], "call_brief.schema.json")
        except SchemaValidationError:
            state["call_brief"] = build_brief(
                {},
                {},
                ctx.request.session_id,
                "[CONTACT_PHONE]",
                ctx.request.call_date.isoformat(),
            )
        # Do not include a previously checkpointed answer twice in memory.
        answer_id = ctx.request.request_id + ":answer"
        state["messages"] = [
            message for message in state["messages"] if message.id != answer_id
        ]
        input_id = ctx.request.request_id + ":input"
        if not any(message.id == input_id for message in state["messages"]):
            state["messages"].append(HumanMessage(content=state["text"], id=input_id))
        return state

    async def _write_failure_memory(self, state: HarnessState, ctx: TurnContext):
        if "write_memory" in ctx.stages:
            if ctx.stages[-1:] == ["write_memory"]:
                state["errors"].append("memory_write_failed")
            return  # A write may have committed; do not repeat it.
        timeout = min(self.deadline, RECOVERY_MEMORY_TIMEOUT_SECONDS)
        try:
            update = await asyncio.wait_for(write_memory(state, ctx), timeout)
            state.update(
                {key: value for key, value in update.items() if key != "messages"}
            )
        except Exception as exc:
            state["errors"].append("memory_write_failed:" + type(exc).__name__)

    def _make_response(self, state: HarnessState, ctx: TurnContext) -> ChatResponse:
        return ChatResponse(
            request_id=ctx.request.request_id,
            session_id=ctx.request.session_id,
            answer=state["answer"],
            status=state["status"],
            call_brief=state["call_brief"],
            trace_id=ctx.request.request_id,
            latency=state["trace"]["latency"],
        )

    def _record_turn(self, state: HarnessState, ctx: TurnContext):
        diagnostic = {
            "request_id": ctx.request.request_id,
            "session_id": ctx.request.session_id,
            "model": self.llm.model,
            "parameters": getattr(self.llm, "parameters", {}),
            "prompt_version": PROMPT_VERSION,
            "stages": ctx.stages,
            "stage_ms": ctx.timings,
            "guardrails": state["verdicts"],
            "errors": list(state["errors"]),
            "provider_first_token_ms": ctx.provider_first_token_ms,
            "model_calls": state.get("model_calls", 0),
            "tool_rounds": state.get("tool_rounds", 0),
            "stream_mode": "buffered_guarded",
            "generated_at": now(),
        }
        for filename, record in (
            ("trace.jsonl", state["trace"]),
            ("diagnostics.jsonl", diagnostic),
        ):
            try:
                self.persist(filename, record)
            except OSError as exc:
                error = "log_write_failed:" + filename + ":" + type(exc).__name__
                diagnostic["errors"].append(error)
                warnings.warn(error, RuntimeWarning, stacklevel=2)

    def persist(self, filename: str, record: dict):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with (self.output_dir / filename).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(clean(record), ensure_ascii=False) + "\n")

    async def end_session(self, session_id: str):
        async with self.locks.setdefault(session_id, asyncio.Lock()):
            if session_id not in self.sessions:
                return {"ok": False, "error": "unknown_session"}
            result = await self.memory.end_session(session_id)
            if result.get("error"):
                return result
            receipt = MemoryEndResult.model_validate(result)
            self.closed_sessions.add(session_id)
            return receipt.model_dump(mode="json")
