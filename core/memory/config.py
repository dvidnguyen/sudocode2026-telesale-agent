"""Memory config: environment values from `.env`, business rules hardcoded here."""

from __future__ import annotations

from dataclasses import dataclass, field

from config.env import int_env, optional_env
from core.btc.shop import with_shop_facts

# Allowed profile keys → days valid (None = never expires).
# Names = BTC slot names (`must_not_ask` / `must_carry_over` in test_set/public_sample): reference_eval.py
# compares them as strings. Per-call facts (quoted price, advised product, order) are episode_events, not profile.
FACT_TTL_DAYS: dict[str, int | None] = with_shop_facts({
    "honorific": None,  # kept once corrected
    "address": 180,  # re-ask after ~6 months (DIEU-CHINH-DE.md: address TTL case)
    "payment": 180,  # COD / bank / momo / zalopay
    "has_children": None,
    "size": 90,  # clothes / shoe size (children outgrow sizes)
    "room_area_m2": 365,  # may change after moving
    "color": 90,  # preferred colour
    "budget_vnd": 30,  # tied to one purchase
    "decision_maker": 180,  # who else decides: "chồng", "vợ", "mẹ"
})

# Facts the customer states that belong to a call, not to the profile (stored as episode events, carried
# into the next Call Brief): BTC `must_carry_over` names.
CALL_FACTS = ("competitor_price_vnd", "objection", "variant_sku")

# Slots that are not profile facts but are tracked per call (episode events / tool results); used by the
# per-turn extractor and the trace (`questions[].slot`, `facts_used`).
EPISODE_SLOTS = (
    "product_advised", "variant_sku", "price_quoted_vnd", "promo_code", "blocker", "objection",
    "competitor_price_vnd", "order_id", "callback_at", "delivery_phone",
)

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
    "objection",  # {"type", "text", "handling", "resolved"}: what the customer objected to and how the agent answered
    "commitment_made",  # {"text", "quote"}: something the shop promised the customer, in the words the agent said
    "sentiment",  # {"value", "reason"}: the customer's mood at the end of the call
)
EVENT_SOURCES = ("tool", "llm", "rule")  # rule: code, no model (e.g. a product the customer named)
OBJECTION_TYPES = ("dat_qua", "so_gia", "can_hoi_nguoi_nha", "chua_can", "khong_tin", "khac")
SENTIMENTS = ("binh_thuong", "hai_long", "kho_chiu", "gian")  # BTC handoff_brief.schema.json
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
