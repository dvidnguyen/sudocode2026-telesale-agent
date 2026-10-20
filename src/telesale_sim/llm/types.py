from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Protocol

from telesale_agent.config.llm_config import LLMRole, ProviderName

MessageRole = Literal["system", "developer", "user", "assistant"]


@dataclass(frozen=True)
class LLMMessage:
    role: MessageRole
    content: str


@dataclass(frozen=True)
class GenerateTextRequest:
    role: LLMRole
    messages: list[LLMMessage]
    temperature: float | None = None
    max_output_tokens: int | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class GenerateTextResult:
    text: str
    provider: ProviderName
    model: str
    raw: object | None = None


class LLMClient(Protocol):
    provider: ProviderName
    model: str

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        """Generate text from provider-specific implementation."""
