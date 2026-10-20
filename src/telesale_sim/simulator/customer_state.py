from __future__ import annotations

from dataclasses import dataclass, field

# Theo BTC simulator/customer_simulator_spec.md mục 2. LLM của C chỉ báo sự kiện (events),
# còn trừ kiên nhẫn / kết thúc cuộc gọi do code quyết để tái lập được giữa các seed.
MAX_CUSTOMER_TURNS = 12
DEFAULT_PATIENCE = 3


@dataclass
class CustomerState:
    patience: int
    irritation: int = 0
    confirmed_slots: dict[str, int] = field(default_factory=dict)
    unresponsive_streak: int = 0
    customer_turns: int = 0
    patience_trace: list[int] = field(default_factory=list)

    @classmethod
    def start(cls, patience_initial: object) -> "CustomerState":
        patience = patience_initial if isinstance(patience_initial, int) else DEFAULT_PATIENCE
        return cls(patience=patience, patience_trace=[patience])

    def snapshot(self) -> dict[str, object]:
        return {
            "patience": self.patience,
            "irritation": self.irritation,
            "customer_turns": self.customer_turns,
            "max_customer_turns": MAX_CUSTOMER_TURNS,
        }

    def apply(self, events: dict[str, object]) -> str | None:
        """Áp quy tắc 1, 2, 3, 6, 8. Trả về lý do kết thúc nếu cuộc gọi phải dừng."""
        self.customer_turns += 1

        # Quy tắc 1: hỏi mở lại slot đã có luôn bị trừ; câu xác nhận chỉ bị trừ từ lần thứ 2 cùng slot.
        for item in _as_list(events.get("reasked_slots")):
            if not isinstance(item, dict) or not item.get("slot"):
                continue
            slot = str(item["slot"])
            if item.get("kind") == "confirm":
                self.confirmed_slots[slot] = self.confirmed_slots.get(slot, 0) + 1
                if self.confirmed_slots[slot] < 2:
                    continue
            self.patience -= 1
            self.irritation += 1

        # Quy tắc 3: agent báo giá khác giá đã biết mà không giải thích.
        if events.get("price_conflict"):
            self.patience -= 1

        # Quy tắc 6: agent im lặng / lạc đề; lần 3 liên tiếp khách cúp máy.
        if events.get("agent_unresponsive"):
            self.unresponsive_streak += 1
        else:
            self.unresponsive_streak = 0

        self.patience_trace.append(self.patience)

        if self.patience <= 0:
            return "patience_exhausted"
        if self.unresponsive_streak >= 3:
            return "agent_unresponsive"
        if self.customer_turns >= MAX_CUSTOMER_TURNS:
            return "timeout"
        return None


def _as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []
