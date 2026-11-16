from __future__ import annotations

import json
import re
from dataclasses import dataclass

from config.llm_config import LLMRole
from simulator.llm.types import GenerateTextRequest, LLMClient, LLMMessage
from simulator.prompt_builder import build_messages_for_role
from simulator.types import SimulationContext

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

        if "{" in raw_text:
            # Broken JSON (tool calls, fields) is never spoken: S137 put a handoff brief into the transcript as words.
            raise ReplyFormatError(f"{self.role} reply is broken JSON after {JSON_RETRIES} retries: {raw_text[:120]}")
        # Plain text without JSON: speak it so the turn is not lost; the loop records a warning.
        return ActorReply({"say": cleanup_turn_text(raw_text)}, self._llm.provider, self._llm.model, raw_text, parse_ok=False)


class ReplyFormatError(RuntimeError):
    """A role kept answering with JSON that does not parse; the journey fails instead of speaking it."""


def parse_json_object(text: str) -> dict[str, object] | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    for candidate in (cleaned[start : end + 1], balance_brackets(cleaned[start:])):
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        return parsed if isinstance(parsed, dict) else None
    return None


def balance_brackets(text: str) -> str:
    """`text` with closing brackets that match nothing dropped and missing ones added (strings untouched).

    Models sometimes close a nested tool call with one `}` too many: `...}}}}]}`.
    """
    out, stack, in_string, escaped = [], [], False, False
    pairs = {"}": "{", "]": "["}
    for ch in text:
        if in_string:
            out.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            stack.append(ch)
        elif ch in pairs:
            if not stack or stack[-1] != pairs[ch]:
                continue
            stack.pop()
            if not stack:
                out.append(ch)
                break
        out.append(ch)
    return "".join(out) + "".join("}" if c == "{" else "]" for c in reversed(stack))


def cleanup_turn_text(text: object) -> str:
    cleaned = str(text or "").strip()
    return re.sub(r"^(C|A|Khách|Nhân viên)\s*:\s*", "", cleaned, flags=re.IGNORECASE).strip()
