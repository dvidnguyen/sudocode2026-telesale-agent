"""Short-term state of one call (graph schema), checkpointed per `thread_id` (= session_id).

`messages` appends via `add_messages`; the other keys have no reducer, so updates overwrite them.
"""

from typing import Annotated

from langgraph.graph import MessagesState

from core.identity.model import Customer


def merge_dicts(current: dict | None, update: dict | None) -> dict:
    """Reducer: later keys win, earlier keys stay (turn notes arrive one turn at a time)."""
    return {**(current or {}), **(update or {})}


class CallState(MessagesState):
    on: str  # YYYY-MM-DD call date; read by BTC tools
    identity: dict  # {"phone": ...} | {"zalo_id": ...} | {"fb_id": ...}
    customer: Customer  # who is speaking: known | ambiguous | unknown
    slots: dict  # facts collected in this call, e.g. {"delivery_phone": ...}
    docs: list[dict]  # policy docs retrieved for the current turn (RAG on only)
    retrieval: dict  # {"query", "chunk_ids", "ms"} of this turn's retrieve step, for the trace; {} when not searched
    version_note: str  # which policy version applies to the order date the customer named (core/knowledge/versions.py); ""
    channel: str  # hotline | chat_fanpage | zalo_oa ...
    brief: dict  # Call Brief built at start_call (core/memory/brief.py); {} when none
    guard_note: str  # correction for the regenerated reply; "" when the last reply passed the guard
    guard_attempts: int  # regenerations asked by the guard in this turn
    guard_force_tool: str  # tool the regenerated reply must call (a booking claimed but not made); "" otherwise
    guard_events: list  # what the guard did this turn: [{"kinds", "removed", "action": regenerate | fallback | flag}], for the trace
    judge_events: list  # approve checkpoint results this turn: [{"tool", "answers", "decision", ...}] (core/agent/judge), for the trace
    pii: dict  # PII vault: "[PHONE_1]" → "0984726714"; the only place real phones / addresses are kept
    turn_notes: Annotated[dict, merge_dicts]  # "<turn>" → TurnNote dict (core/agent/observe.py), written after the reply
    route: dict  # {"intent", "tools", "hint", "cue"} of the current turn (core/agent/router.py)
