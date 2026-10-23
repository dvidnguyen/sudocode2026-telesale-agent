from __future__ import annotations

from datetime import date
from typing import Any, Literal, Protocol
from uuid import uuid4

from langchain_core.messages import AIMessage, BaseMessage
from pydantic import BaseModel, ConfigDict, Field


class RequestConflict(ValueError):
    """Request ID or session binding conflict, mapped to HTTP 409."""


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(default_factory=lambda: str(uuid4()), min_length=1, max_length=128)
    session_id: str = Field(min_length=1, max_length=128)
    channel: Literal["hotline", "chat_fanpage", "zalo_oa", "web_chat", "other"] = "hotline"
    channel_identity: str = Field(min_length=1, max_length=256)
    call_date: date = date(2026, 10, 15)
    text: str = Field(min_length=1, max_length=12000)
    config: Literal["full", "baseline_no_memory"] = "full"
    scenario_id: str = "interactive"
    call: Literal["call_1", "call_2", "call_3"] = "call_1"
    input_mode: Literal["clean", "asr_transcript", "chat_teencode"] = "clean"


class ChatResponse(BaseModel):
    request_id: str
    session_id: str
    answer: str
    status: Literal["ok", "fallback"]
    call_brief: dict[str, Any]
    trace_id: str
    latency: dict[str, int]


class MemoryPort(Protocol):
    async def read(self, customer_id: str, session_id: str, cross_session: bool = True) -> dict: ...
    async def write(self, customer_id: str, session_id: str, writes: list[dict], messages: list[dict], metadata: dict | None = None) -> dict: ...
    async def end_session(self, session_id: str) -> dict: ...


class RagPort(Protocol):
    async def retrieve(self, query: str, on: str) -> dict: ...


class ToolPort(Protocol):
    async def list_tools(self) -> list[dict]: ...
    async def call(self, name: str, args: dict) -> dict: ...


class LLMPort(Protocol):
    model: str
    async def reply(self, messages: list[BaseMessage], tools: list[dict]) -> AIMessage: ...


class GuardrailVerdict(BaseModel):
    action: Literal["pass", "rewrite", "block"]
    reasons: list[str] = Field(default_factory=list)


class RetrieveRequest(BaseModel):
    query: str
    on: date


class RetrievedChunk(BaseModel):
    chunk_id: str
    text: str
    source: str
    version: str
    restricted: bool = False
    outdated: bool = False


class RetrieveResult(BaseModel):
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    abstained: bool
    mock: bool = False


class MemoryRead(BaseModel):
    customer_id: str
    session_id: str
    cross_session: bool = True


class MemoryWrite(BaseModel):
    key: str
    value: Any = None
    op: Literal["set", "supersede", "delete"]
    source: str
    customer_id: str
    source_kind: Literal["customer", "tool", "agent", "seed"] = "customer"
    layer: Literal["working", "episodic", "semantic"] = "working"
    on: date
