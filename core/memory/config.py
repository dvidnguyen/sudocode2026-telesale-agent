"""Memory config: environment values from `.env`, business rules hardcoded here."""

from __future__ import annotations

from dataclasses import dataclass, field

from config.env import int_env, optional_env

# Allowed profile keys → days valid (None = never expires).
# Source: BTC scenario `must_not_ask` slots and the address TTL case (DIEU-CHINH-DE.md).
# Per-call facts (quoted price, advised product) are episode_events, not profile.
FACT_TTL_DAYS: dict[str, int | None] = {
    "honorific": None,  # kept once corrected
    "address": 180,  # re-ask after ~6 months
    "payment_method": 180,  # COD / bank transfer
    "has_children": None,
    "child_size": 90,  # children outgrow sizes
    "room_area_m2": 365,  # may change after moving
    "preferred_color": 90,
    "budget_vnd": 30,  # tied to one purchase
}

# Enums from BTC contracts (handoff_brief / call_brief schemas).
CHANNELS = ("hotline", "zalo_oa", "chat_fanpage", "web_chat", "other")
OUTCOMES = ("hen_goi_lai", "chot_don", "tu_choi", "chuyen_may", "khac")

# Episode event whitelist. Anything else is rejected on write.
EVENT_TYPES = (
    "product_advised",
    "price_quoted",
    "competitor_price",
    "blocker_raised",
    "blocker_resolved",
    "question_open",
    "question_answered",
    "fact_stated",
    "callback_scheduled",
    "order_created",
    "order_updated",
    "handoff",
    "identity_confirmed",
    "data_deletion_requested",
)
EVENT_SOURCES = ("tool", "llm", "crm_seed")
# Closing event → the event type it must reference via ref_event_id.
CLOSES = {"blocker_resolved": "blocker_raised", "question_answered": "question_open"}


@dataclass(frozen=True)
class MemoryConfig:
    # default_factory reads env on each MemoryConfig().
    # Postgres shared with the checkpointer; empty → open_pool() raises.
    postgres_uri: str = field(default_factory=lambda: optional_env("HARNESS_POSTGRES_URI", ""))
    pool_size: int = field(default_factory=lambda: int_env("HARNESS_POSTGRES_POOL_SIZE", 10))
    # Number of recent turns put into the prompt.
    history_turns: int = field(default_factory=lambda: int_env("MEMORY_HISTORY_TURNS", 16))
    # Per-instance copy of FACT_TTL_DAYS.
    ttl_days: dict[str, int | None] = field(default_factory=lambda: dict(FACT_TTL_DAYS))

    def is_allowed_key(self, key: str) -> bool:
        return key in self.ttl_days
