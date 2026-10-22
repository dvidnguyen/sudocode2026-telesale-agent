from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Speaker = Literal["C", "A"]
EndedBy = Literal["agent", "customer", "timeout"]


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, object]
    result: dict[str, object]


@dataclass(frozen=True)
class ConversationTurn:
    turn_id: str
    speaker: Speaker
    text: str
    provider: str | None = None
    model: str | None = None
    # A: các tool đã gọi trước khi nói câu này. C: sự kiện mà simulator dùng để trừ kiên nhẫn.
    tool_calls: tuple[ToolCall, ...] = ()
    events: dict[str, object] | None = None


SessionPlan = dict[str, str]


@dataclass(frozen=True)
class RoleFacts:
    customer: dict[str, object]
    agent: dict[str, object]


@dataclass(frozen=True)
class SimulationContext:
    session: SessionPlan
    generation_facts: dict[str, object]
    role_facts: RoleFacts
    persona: dict[str, object]
    product: dict[str, object]
    # Hồ sơ nhập vai của C (data/persona_profiles.json): tính cách, cách nói, câu mẫu, giọng vùng.
    profile: dict[str, object] = field(default_factory=dict)
    # Playbook + policy + FAQ + spec của BTC, chỉ đưa cho A.
    agent_knowledge: str = ""


@dataclass
class SessionResult:
    """Kết quả một session đã sinh xong. Là đơn vị ghi ra transcripts.jsonl."""

    session_id: str
    turns: list[ConversationTurn]
    outcome: str
    outcome_source: Literal["tool", "customer", "simulator"]
    ended_by: EndedBy
    patience_trace: list[int]
    warnings: list[str] = field(default_factory=list)
