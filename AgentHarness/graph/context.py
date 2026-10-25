"""Injected dependencies and private runtime data; never checkpoint this module."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from time import perf_counter
from typing import TYPE_CHECKING, Awaitable, Callable

from langchain_core.language_models import BaseChatModel
from langgraph.graph.state import CompiledStateGraph

from AgentHarness.contracts.models import ChatRequest, MemoryPort, RagPort, ToolPort
from AgentHarness.guardrails import clean

if TYPE_CHECKING:
    from AgentHarness.tools.policy import ToolExecutor

EventSink = Callable[[dict], Awaitable[None]]


@dataclass
class SessionRuntime:
    """Security/lifecycle data only. Conversation messages live in checkpoints."""

    binding: str
    turn: int = 0
    customer_id: str = ""
    vault: dict[str, str] = field(default_factory=dict)
    confirmed_customer: dict | None = None
    proposal: dict | None = None
    force_readback: str = ""
    actions: dict[str, dict] = field(default_factory=dict)
    uncertain_action: str = ""


@dataclass(frozen=True)
class Dependencies:
    model: BaseChatModel
    tools: ToolPort
    memory: MemoryPort
    rag: RagPort
    executor: ToolExecutor
    agent: CompiledStateGraph
    run_id: str
    max_rounds: int


@dataclass
class TurnContext:
    request: ChatRequest
    deps: Dependencies
    session: SessionRuntime
    emit: EventSink | None = None
    started: float = field(default_factory=perf_counter)
    identified_at: float = 0.0
    customer_id: str = ""
    phone: str = ""
    provider_first_token_ms: int | None = None
    stages: list[str] = field(default_factory=list)
    timings: dict[str, int] = field(default_factory=dict)
    evidence: list[dict] = field(default_factory=list)
    agent_errors: list[str] = field(default_factory=list)
    rag_result: dict = field(default_factory=lambda: {"chunks": [], "abstained": True})
    tool_rounds: int = 0
    model_calls: int = 0
    draft_had_pii: bool = False
    tool_lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def vault(self):
        return self.session.vault

    def safe(self, value):
        return clean(value, self.vault)

    def restore(self, value):
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        if isinstance(value, str):
            if value == "[CONTACT_PHONE]":
                return self.phone
            for token, raw in self.vault.items():
                value = value.replace(token, raw)
        return value


@dataclass(frozen=True)
class AgentContext:
    turn: TurnContext
    state: dict
