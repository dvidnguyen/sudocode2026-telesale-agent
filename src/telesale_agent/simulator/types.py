from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

from telesale_agent.config.llm_config import LLMRole

Speaker = Literal["C", "A"]


@dataclass(frozen=True)
class ConversationTurn:
    turn_id: str
    speaker: Speaker
    text: str
    spoken_text: str | None = None


SessionPlan = dict[str, str]


@dataclass(frozen=True)
class SimulationContext:
    session: SessionPlan
    journey_sessions: list[SessionPlan]
    generation_facts: dict[str, object]
    customer: dict[str, object] | None
    persona: dict[str, object] | None
    product: dict[str, object] | None
    source_facts: dict[str, object]


class SimulatorActor(Protocol):
    role: LLMRole

    def next_turn(
        self,
        context: SimulationContext,
        previous_turns: list[ConversationTurn],
    ) -> ConversationTurn:
        """Generate one next simulator turn."""
