"""Short-term state of one call (graph schema), checkpointed per `thread_id` (= session_id).

`messages` appends via `add_messages`; the other keys have no reducer, so updates overwrite them.
"""

from langgraph.graph import MessagesState

from core.identity.model import Customer


class CallState(MessagesState):
    on: str  # YYYY-MM-DD call date; read by BTC tools
    identity: dict  # {"phone": ...} | {"zalo_id": ...} | {"fb_id": ...}
    customer: Customer  # who is speaking: known | ambiguous | unknown | mismatch
    slots: dict  # facts collected in this call, e.g. {"delivery_phone": ...}
    docs: list[dict]  # policy docs retrieved for the current turn (RAG on only)
