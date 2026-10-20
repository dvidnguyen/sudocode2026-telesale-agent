from __future__ import annotations

import re

from telesale_agent.config.llm_config import LLMRole
from telesale_agent.llm.types import GenerateTextRequest, LLMClient
from telesale_agent.simulator.prompt_builder import build_messages_for_role
from telesale_agent.simulator.types import ConversationTurn, SimulationContext


class LLMSimulatorActor:
    def __init__(self, role: LLMRole, llm: LLMClient):
        self.role = role
        self._llm = llm

    def next_turn(
        self,
        context: SimulationContext,
        previous_turns: list[ConversationTurn],
    ) -> ConversationTurn:
        result = self._llm.generate_text(
            GenerateTextRequest(
                role=self.role,
                messages=build_messages_for_role(self.role, context, previous_turns),
                metadata={
                    "session_id": context.session["session_id"],
                    "provider": self._llm.provider,
                    "model": self._llm.model,
                },
            )
        )

        return ConversationTurn(
            turn_id=_next_turn_id(context.session["session_id"], len(previous_turns) + 1),
            speaker="C" if self.role == "customer" else "A",
            text=_cleanup_turn_text(result.text),
        )


def _next_turn_id(session_id: str, turn_no: int) -> str:
    return f"{session_id}-T{turn_no:03d}"


def _cleanup_turn_text(text: str) -> str:
    cleaned = text.strip()
    return re.sub(r"^(C|A|Khách|Nhân viên)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
