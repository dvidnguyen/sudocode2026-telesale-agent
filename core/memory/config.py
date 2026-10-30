"""Cấu hình của memory: giá trị theo môi trường đọc từ `.env`, quy tắc nghiệp vụ viết cứng ở đây."""

from __future__ import annotations

from dataclasses import dataclass, field

from config.env import int_env, optional_env

# Key profile được phép lưu và số ngày còn hiệu lực (None = không hết hạn).
# Nguồn: slot `must_not_ask` trong kịch bản BTC và ca TTL địa chỉ (DIEU-CHINH-DE.md).
# Thứ thuộc về một cuộc gọi (giá đã báo, sản phẩm đã tư vấn) là event trong episode_events, không ở đây.
FACT_TTL_DAYS: dict[str, int | None] = {
    "honorific": None,  # khách sửa cách xưng hô ("gọi em là anh") thì giữ luôn
    "address": 180,  # khách quay lại sau 8 tháng phải hỏi lại địa chỉ
    "payment_method": 180,  # COD / chuyển khoản, đổi khi đổi hoàn cảnh
    "has_children": None,
    "child_size": 90,  # trẻ lớn nhanh, size cũ sau vài tháng là sai
    "room_area_m2": 365,  # phòng ít đổi, nhưng có thể chuyển nhà
    "preferred_color": 90,
    "budget_vnd": 30,  # ngân sách gắn với một lần mua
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
    # default_factory đọc env mỗi lần tạo MemoryConfig(), nên test đổi env được sau khi import.
    # Long-term dùng chung Postgres với short-term (checkpointer). Rỗng thì open_pool() báo lỗi.
    postgres_uri: str = field(default_factory=lambda: optional_env("HARNESS_POSTGRES_URI", ""))
    pool_size: int = field(default_factory=lambda: int_env("HARNESS_POSTGRES_POOL_SIZE", 10))
    # Số lượt gần nhất đưa vào prompt. Cuộc dài nhất trong đề là 16 lượt nên 16 vẫn giữ trọn một cuộc.
    history_turns: int = field(default_factory=lambda: int_env("MEMORY_HISTORY_TURNS", 16))
    # Bản copy riêng cho mỗi instance: test sửa không làm hỏng hằng số gốc.
    ttl_days: dict[str, int | None] = field(default_factory=lambda: dict(FACT_TTL_DAYS))

    def is_allowed_key(self, key: str) -> bool:
        return key in self.ttl_days
