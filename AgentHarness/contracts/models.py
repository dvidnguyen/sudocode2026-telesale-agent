from __future__ import annotations

from datetime import date
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field


class RequestConflict(ValueError):
    """Request ID or session binding conflict, mapped to HTTP 409."""


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(
        default_factory=lambda: str(uuid4()), min_length=1, max_length=128
    )
    session_id: str = Field(min_length=1, max_length=128)
    channel: Literal["hotline", "chat_fanpage", "zalo_oa", "web_chat", "other"] = (
        "hotline"
    )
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


class ToolPort(Protocol):
    async def list_tools(self) -> list[dict]: ...
    async def call(self, name: str, args: dict) -> dict: ...


class GuardrailVerdict(BaseModel):
    action: Literal["pass", "rewrite", "block"]
    reasons: list[str] = Field(default_factory=list)
