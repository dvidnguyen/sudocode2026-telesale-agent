from __future__ import annotations

import json
import re
from dataclasses import dataclass

from telesale_sim.config.llm_config import LLMRole
from telesale_sim.llm.types import GenerateTextRequest, LLMClient, LLMMessage
from telesale_sim.simulator.prompt_builder import build_messages_for_role
from telesale_sim.simulator.types import SimulationContext

JSON_RETRIES = 1


@dataclass(frozen=True)
class ActorReply:
    data: dict[str, object]
    provider: str
    model: str
    raw_text: str
    parse_ok: bool


class LLMSimulatorActor:
    """Gọi LLM của một vai và parse JSON reply. Logic hội thoại nằm ở generation/conversation_loop.py."""

    def __init__(self, role: LLMRole, llm: LLMClient):
        self.role = role
        self._llm = llm

    def reply(self, context: SimulationContext, **prompt_kwargs: object) -> ActorReply:
        messages = build_messages_for_role(self.role, context, **prompt_kwargs)  # type: ignore[arg-type]
        raw_text = ""
        for attempt in range(JSON_RETRIES + 1):
            result = self._llm.generate_text(
                GenerateTextRequest(
                    role=self.role,
                    messages=messages,
                    metadata={
                        "session_id": context.session["session_id"],
                        "provider": self._llm.provider,
                        "model": self._llm.model,
                    },
                )
            )
            raw_text = result.text
            data = parse_json_object(raw_text)
            if data is not None:
                return ActorReply(data, self._llm.provider, self._llm.model, raw_text, parse_ok=True)
            if attempt < JSON_RETRIES:
                messages = [
                    *messages,
                    LLMMessage(role="assistant", content=raw_text),
                    LLMMessage(role="user", content="Output trên không phải JSON hợp lệ. Trả lại đúng một JSON object."),
                ]

        # Hết lượt retry: coi toàn bộ text là lời nói để không mất turn, loop sẽ ghi warning.
        return ActorReply({"say": cleanup_turn_text(raw_text)}, self._llm.provider, self._llm.model, raw_text, parse_ok=False)


def parse_json_object(text: str) -> dict[str, object] | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def cleanup_turn_text(text: object) -> str:
    cleaned = str(text or "").strip()
    return re.sub(r"^(C|A|Khách|Nhân viên)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
