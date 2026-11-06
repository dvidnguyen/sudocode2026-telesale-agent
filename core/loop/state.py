"""Short-term state of one call (graph schema), checkpointed per `thread_id` (= session_id).

`messages` appends via `add_messages`; the other keys have no reducer, so updates overwrite them.
"""

from langgraph.graph import MessagesState

from core.identity.model import Customer


class CallState(MessagesState):
    on: str  # YYYY-MM-DD call date; read by BTC tools
    identity: dict  # {"phone": ...} | {"zalo_id": ...} | {"fb_id": ...}
    customer: Customer  # who is speaking: known | ambiguous | unknown
    slots: dict  # facts collected in this call, e.g. {"delivery_phone": ...}
    docs: list[dict]  # policy docs retrieved for the current turn (RAG on only)
    channel: str  # hotline | chat_fanpage | zalo_oa ...
    brief: dict  # Call Brief built at start_call (core/memory/brief.py); {} when none
    guard_note: str  # correction for the regenerated reply; "" when the last reply passed the guard
    guard_attempts: int  # regenerations asked by the guard in this turn
