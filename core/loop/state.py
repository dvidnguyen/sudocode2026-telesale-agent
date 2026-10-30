"""Short-term state of one call (graph schema), checkpointed per `thread_id` (= session_id).

`messages` appends via `add_messages`; `on` and `identity` have no reducer, so updates overwrite them.
"""

from langgraph.graph import MessagesState


class CallState(MessagesState):
    on: str  # YYYY-MM-DD call date; read by BTC tools
    identity: dict  # {"phone": ...} | {"zalo_id": ...} | {"fb_id": ...}
