"""JSON contract shared by the harness and a customer-memory implementation."""

from datetime import date as Date
from datetime import datetime
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class MemoryRead(BaseModel):
    customer_id: str
    session_id: str
    cross_session: bool = True


class MemoryWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(min_length=1)
    value: Any = None
    op: Literal["set", "supersede", "delete"]
    source: str
    customer_id: str
    source_session_id: str
    event_id: str = ""
    sequence: int = Field(default=0, ge=0)
    occurred_at: datetime | None = None
    on: Date | None = None
    source_kind: Literal["customer", "tool", "agent", "seed"] = "customer"
    layer: Literal["working", "episodic", "semantic"] = "working"


class MemorySession(BaseModel):
    session_id: str
    writes: list[MemoryWrite] = Field(default_factory=list)
    messages: list[dict] = Field(default_factory=list)
    ended: bool = False
    date: Date | None = None
    channel: str = "hotline"
    summary: str = "Lịch sử từ bộ nhớ mock"


class MemoryResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: dict[str, MemoryWrite] = Field(default_factory=dict)
    sessions: list[MemorySession] = Field(default_factory=list)
    mock: bool = False


class MemoryWriteResult(BaseModel):
    ok: Literal[True]
    count: int = Field(ge=0)


class MemoryEndResult(BaseModel):
    ok: Literal[True]
    closed: int = Field(ge=0)


class MemoryPort(Protocol):
    async def read(
        self, customer_id: str, session_id: str, cross_session: bool = True
    ) -> dict: ...
    async def write(
        self,
        customer_id: str,
        session_id: str,
        writes: list[dict],
        messages: list[dict],
        metadata: dict | None = None,
    ) -> dict: ...
    async def end_session(self, session_id: str) -> dict: ...
