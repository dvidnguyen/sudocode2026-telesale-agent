"""Retrieval data is validated and filtered before it reaches a model."""

from datetime import date
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1)
    on: date


class RetrievedChunk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    source: str = Field(min_length=1)
    version: str = Field(min_length=1)
    valid_from: date
    valid_to: date | None = None
    restricted: bool = False
    outdated: bool = False

    @model_validator(mode="after")
    def validate_effective_range(self):
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError("valid_to must be on or after valid_from")
        return self

    def usable_on(self, on: date) -> bool:
        return (
            not self.restricted
            and not self.outdated
            and self.valid_from <= on
            and (self.valid_to is None or on <= self.valid_to)
        )


class RetrieveResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunks: list[RetrievedChunk] = Field(default_factory=list)
    abstained: bool
    reason: str | None = None
    mock: bool = False
    on: date | None = None

    def usable(self, on: date) -> "RetrieveResult":
        chunks = (
            []
            if self.abstained
            else [chunk for chunk in self.chunks if chunk.usable_on(on)]
        )
        reason = None if chunks else self.reason or "no_usable_evidence"
        return self.model_copy(
            update={
                "chunks": chunks,
                "abstained": not chunks,
                "reason": reason,
                "on": on,
            }
        )


class RagPort(Protocol):
    async def retrieve(self, query: str, on: str) -> dict: ...
