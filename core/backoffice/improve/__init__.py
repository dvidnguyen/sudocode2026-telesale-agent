"""Synthetic-only, single-process call inspection and knowledge-gap candidates.

The database uses the existing ``core.backoffice.improve.knowledge_gap`` gaps table for review and
publication. Candidate text is model-generated or copied from a handoff brief;
it is not a transcript and is not a confirmed knowledge gap.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from langchain_core.messages import AIMessage

from core.agent.pii import hide
from core.agent.observe import ABSTAIN_RX
from core.agent.prompts import CLOSING_CUE
from core.memory.consolidate import final_replies, tool_calls


@dataclass(frozen=True)
class CallIdentity:
    source: str
    execution_id: str
    config: str
    scenario: str
    call: str
    session: str
    run_id: str = ""

    def __post_init__(self) -> None:
        if any(not isinstance(v, str) for v in asdict(self).values()):
            raise ValueError("Call identity fields must be strings")
        if not self.source.strip() or not self.session.strip():
            raise ValueError("Call identity requires source and session")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()




def _questions(value: Any) -> list[str] | None:
    if not isinstance(value, list) or any(not isinstance(x, str) or not x.strip() for x in value):
        return None
    return [x.strip() for x in value]


def _field(obj: Any, name: str) -> Any:
    return obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)


def _turns(messages: list) -> list[tuple[int, str | None, AIMessage]]:
    return final_replies(messages)


def _conversation(messages: list) -> tuple[str, set[int]]:
    turns = _turns(messages)
    lines = [f"Turn {number} customer: {customer if customer and customer != CLOSING_CUE else ''}\nTurn {number} agent: {reply.text}"
             for number, customer, reply in turns if number]
    return "\n".join(lines), {number for number, _, _ in turns if number}


def _observed(messages: list) -> list[tuple[str, int, str, str, int | None, str]]:
    signals = []
    for turn, customer, reply in _turns(messages):
        if customer is None or not customer.strip() or customer.strip() == CLOSING_CUE:
            continue
        if not (ABSTAIN_RX.search(reply.text) or "chưa thể xác nhận" in reply.text.casefold()):
            continue
        context = customer.strip()[:240]
        evidence = hide(reply.text.strip())[:240]
        signals.append((f"agent_uncertainty:{turn}", turn, context, "unknown", None, evidence))
    return signals


def _uncertain_cases(value: Any, agent_turns: set[int], uncertain_turns: set[int]) -> list[tuple[int, str, int | None]] | None:
    if not isinstance(value, list):
        return None
    cases = []
    for case in value:
        if not isinstance(case, dict):
            return None
        question, turn, answered = case.get("question"), case.get("turn"), case.get("answered_later_turn")
        if (not isinstance(question, str) or not question.strip() or question == CLOSING_CUE or type(turn) is not int
                or turn not in agent_turns or "answered_later_turn" not in case
                or (answered is not None and (type(answered) is not int or answered <= turn or answered not in agent_turns))):
            return None
        cases.append((turn, question.strip(), None if answered in uncertain_turns else answered))
    return cases


def _handoffs(messages: list, extra: list | None) -> list[tuple[str, int | None, str, str, int | None, str | None]]:
    signals = []
    for call_index, (turn, name, args, result) in enumerate(tool_calls(messages)):
        if name != "handoff__transfer" or result.get("error") or not result.get("ticket_id"):
            continue
        brief = args.get("brief")
        reason = brief.get("escalation_reason") if isinstance(brief, dict) else None
        if isinstance(reason, str) and reason.strip() and reason.strip() != "ngoai_pham_vi_tai_lieu":
            continue
        questions = _questions(brief.get("open_questions")) if isinstance(brief, dict) else None
        for index, question in enumerate(questions or []):
            signals.append((f"handoff:{call_index}:{index}", turn, question, "unknown", None, None))
    # Explicit signals must carry a stable source identifier and optional turn.
    for signal in extra or []:
        if not isinstance(signal, dict):
            continue
        reason = signal.get("escalation_reason")
        if isinstance(reason, str) and reason.strip() and reason.strip() != "ngoai_pham_vi_tai_lieu":
            continue
        question, source, turn = signal.get("question"), signal.get("source_id"), signal.get("turn")
        if (isinstance(question, str) and question.strip() and isinstance(source, str) and source.strip()
                and (turn is None or isinstance(turn, int) and not isinstance(turn, bool) and turn >= 0)):
            signals.append(("handoff:" + source, turn, question.strip(), "unknown", None, None))
    return signals

from core.backoffice.improve.pipeline import C5Pipeline as C5Pipeline


