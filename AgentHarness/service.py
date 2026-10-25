"""Request lifecycle only: identity binding, idempotency, deadline and graph I/O."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage

from AgentHarness.briefs import build_brief
from AgentHarness.contracts.models import ChatRequest, ChatResponse, RequestConflict
from AgentHarness.contracts.validation import validate_btc
from AgentHarness.graph.agent import build_agent
from AgentHarness.graph.builder import build_graph
from AgentHarness.graph.context import Dependencies, SessionRuntime, TurnContext
from AgentHarness.graph.nodes.write_memory import write_memory
from AgentHarness.graph.nodes.write_trace import write_trace
from AgentHarness.graph.prompts import PROMPT_VERSION
from AgentHarness.graph.state import new_turn
from AgentHarness.graph.utils import now
from AgentHarness.guardrails import FALLBACK, clean, redact
from AgentHarness.tools.policy import ToolExecutor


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
        self.llm, self.tools, self.memory, self.rag = llm, tools, memory, rag
        self.output_dir = Path(output_dir)
        self.deadline, self.max_rounds = deadline, max_rounds
        self.run_id = str(uuid4())
        self.graph = build_graph()
        self.sessions: dict[str, SessionRuntime] = {}
        self.cache, self.locks, self.request_locks = {}, {}, {}
        self.closed_sessions = set()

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

    async def chat(self, request: ChatRequest, emit=None):
        fingerprint = hashlib.sha256(request.model_dump_json().encode()).hexdigest()
        async with self.request_locks.setdefault(request.request_id, asyncio.Lock()):
            if request.request_id in self.cache:
                previous, response = self.cache[request.request_id]
                if previous != fingerprint:
                    raise RequestConflict("request_id reused with different content")
                if emit:
                    await emit({"event": "answer", "data": {"text": response.answer}})
                return response.model_copy(deep=True)
            async with self.locks.setdefault(request.session_id, asyncio.Lock()):
                if request.session_id in self.closed_sessions:
                    raise RequestConflict("session is closed")
                binding = hashlib.sha256(
                    f"{request.channel}:{request.channel_identity}:{request.config}".encode()
                ).hexdigest()
                session = self.sessions.setdefault(
                    request.session_id, SessionRuntime(binding)
                )
                if session.binding != binding:
                    raise RequestConflict("session identity/config cannot change")
                session.turn += 1
                session.force_readback = ""
                ctx = TurnContext(request, self.deps, session, emit=emit)
                config = {
                    "configurable": {"thread_id": request.session_id},
                    "recursion_limit": 40,
                }
                initial = new_turn(request.request_id, request.session_id)
                try:
                    state = await asyncio.wait_for(
                        self.graph.ainvoke(initial, config=config, context=ctx),
                        self.deadline,
                    )
                except Exception as exc:
                    state = await self._recover(initial, ctx, config, exc)
                response = self._response(state, ctx)
                self.cache[request.request_id] = (fingerprint, response)
                if emit:
                    await emit({"event": "answer", "data": {"text": response.answer}})
                return response

    async def _recover(self, initial, ctx, config, exc):
        """Finalize a failed turn without replaying business tools."""
        snapshot = await self.graph.aget_state(config)
        state = {**initial, "messages": snapshot.values.get("messages", [])}
        if snapshot.values.get("request_id") == ctx.request.request_id:
            state.update(snapshot.values)
        state.update(
            text=state.get("text") or redact(ctx.request.text),
            answer=FALLBACK,
            draft=FALLBACK,
            status="fallback",
            errors=state.get("errors", []) + ["turn_failed:" + type(exc).__name__],
        )
        # Include successful calls collected inside an interrupted inner agent.
        state["tool_calls"] = list(state.get("tool_calls", []))
        for evidence in ctx.evidence:
            if evidence not in state["tool_calls"]:
                state["tool_calls"].append(evidence)
        ctx.customer_id = ctx.customer_id or "unresolved"
        if not state["call_brief"]:
            state["call_brief"] = build_brief(
                {},
                {},
                ctx.request.session_id,
                "[CONTACT_PHONE]",
                ctx.request.call_date.isoformat(),
            )
        input_id = ctx.request.request_id + ":input"
        if not any(message.id == input_id for message in state["messages"]):
            state["messages"] = [
                *state["messages"],
                HumanMessage(content=state["text"], id=input_id),
            ]
        if ctx.stages[-1:] == ["write_memory"]:
            # A failed write may have committed remotely; do not replay it.
            state["errors"].append("memory_write_failed")
        else:
            try:
                update = await write_memory(state, ctx)
                state.update({k: v for k, v in update.items() if k != "messages"})
            except Exception as memory_exc:
                state["errors"].append(
                    "memory_write_failed:" + type(memory_exc).__name__
                )
        state.update(await write_trace(state, ctx))
        await self.graph.aupdate_state(
            config,
            {
                **{k: v for k, v in state.items() if k != "messages"},
                "messages": [
                    HumanMessage(content=state["text"], id=input_id),
                    AIMessage(content=FALLBACK, id=ctx.request.request_id + ":answer"),
                ],
            },
            as_node="write_trace",
        )
        return state

    def _response(self, state, ctx):
        validate_btc(state["call_brief"], "call_brief.schema.json")
        validate_btc(state["trace"], "trace_log.schema.json")
        diagnostic = {
            "request_id": ctx.request.request_id,
            "session_id": ctx.request.session_id,
            "model": self.llm.model,
            "parameters": getattr(self.llm, "parameters", {}),
            "prompt_version": PROMPT_VERSION,
            "stages": ctx.stages,
            "stage_ms": ctx.timings,
            "guardrails": state["verdicts"],
            "errors": state["errors"],
            "provider_first_token_ms": ctx.provider_first_token_ms,
            "model_calls": ctx.model_calls,
            "tool_rounds": ctx.tool_rounds,
            "stream_mode": "buffered_guarded",
            "generated_at": now(),
        }
        self.persist("trace.jsonl", state["trace"])
        self.persist("diagnostics.jsonl", diagnostic)
        return ChatResponse(
            request_id=ctx.request.request_id,
            session_id=ctx.request.session_id,
            answer=state["answer"],
            status=state["status"],
            call_brief=state["call_brief"],
            trace_id=ctx.request.request_id,
            latency=state["trace"]["latency"],
        )

    def persist(self, filename, record):
        self.output_dir.mkdir(parents=True, exist_ok=True)
        with (self.output_dir / filename).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(clean(record), ensure_ascii=False) + "\n")

    async def end_session(self, session_id):
        async with self.locks.setdefault(session_id, asyncio.Lock()):
            if session_id not in self.sessions:
                return {"ok": False, "error": "unknown_session"}
            result = await self.memory.end_session(session_id)
            self.closed_sessions.add(session_id)
            return result
