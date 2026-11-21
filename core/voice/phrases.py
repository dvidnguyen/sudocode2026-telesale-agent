"""Short lines the voice harness says by itself, fitted to the moment instead of one canned sentence.

Four moments: picking up the call, a slow turn (nothing said after `hold_after_s`), the customer talking while the
agent is still working, and audio the ASR could not read. Rules: at most one such line per turn, the wording
follows what the customer asked (price, stock, order, policy) and how they are addressed, and a call never hears
the same line twice in a row.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from core.agent.normalize import fold

# What the customer's turn is about (folded text: lower-case, no diacritics) → what "let me check" should name.
_TOPICS = (
    ("price", re.compile(r"\b(gia|bao nhieu|tien|tong|ngan sach|khuyen mai|km|giam|uu dai|tra gop)\b")),
    ("stock", re.compile(r"\b(con hang|het hang|ton|kho|con mau|con size|co san|con khong|mau nao|size nao)\b")),
    ("order", re.compile(r"\b(don|giao|ship|van chuyen|nhan hang|ma don|huy|doi dia chi)\b")),
    ("policy", re.compile(r"\b(doi tra|bao hanh|chinh sach|hoan tien|tra hang|dieu kien)\b")),
)
# The customer checks we are still there ("alo", "lâu vậy", "còn đó không") rather than adding something.
_PRESENCE = re.compile(r"\b(alo|a lo|lau (vay|qua|the)|con (do|o do|nghe) (khong|ko|k)|em oi|sao lau|xong chua)\b")

_HOLD = {
    "price": ("Dạ, {x} đợi em xíu, em xem giá cho {x} ạ.", "Dạ, {x} cho em một chút, em tính giá cho {x} ngay ạ."),
    "stock": ("Dạ, {x} chờ em chút, em xem bên em còn hàng không ạ.", "Dạ, {x} đợi em xíu, em kiểm tra kho cho {x} ạ."),
    "order": ("Dạ, {x} chờ em chút, em kiểm tra đơn cho {x} ạ.", "Dạ, {x} đợi em xíu, em xem thông tin giao hàng ạ."),
    "policy": ("Dạ, {x} đợi em xíu, em xem lại chính sách cho chắc ạ.",
               "Dạ, {x} cho em một chút, em tra đúng điều khoản cho {x} ạ."),
    None: ("Dạ, {x} cho em một chút ạ.", "Dạ vâng, {x} chờ em xíu nhé."),
}
_STILL_HERE = ("Dạ em vẫn đây ạ, em đang kiểm tra trên hệ thống, {x} chờ em thêm chút nhé.",
               "Dạ em nghe ạ, hệ thống đang trả kết quả, {x} đợi em xíu thôi ạ.")
_NOTED = ("Dạ vâng, em ghi nhận thêm ạ.", "Dạ, em nghe rồi ạ, em xử lý luôn cho {x} nhé.")
_UNCLEAR = ("Dạ, em chưa nghe rõ, {x} nói lại giúp em được không ạ?",
            "Dạ, tiếng hơi nhỏ, {x} nói lại giúp em chút nhé.")
_PICKUP = ("Dạ, em nghe ạ.", "Dạ alo, em nghe đây ạ.")


def address_of(customer: dict | None) -> str:
    """How the agent addresses the caller: their honorific when known, else the neutral "mình"."""
    honorific = ((customer or {}).get("honorific") or "").strip().lower()
    return honorific if honorific and honorific not in {"anh/chị", "anh chị"} else "mình"


def topic_of(text: str) -> str | None:
    folded = fold(text or "")
    for name, rx in _TOPICS:
        if rx.search(folded):
            return name
    return None


@dataclass
class Phrases:
    """Per-call memory of what the harness already said, so lines rotate and never repeat back to back."""

    customer: dict | None = None
    _last: dict[str, str] = field(default_factory=dict)
    _turn: dict[str, int] = field(default_factory=dict)

    def _pick(self, kind: str, options: tuple[str, ...]) -> str:
        i = self._turn.get(kind, 0)
        choice = options[i % len(options)]
        if choice == self._last.get(kind) and len(options) > 1:
            i += 1
            choice = options[i % len(options)]
        self._turn[kind], self._last[kind] = i + 1, choice
        return choice.format(x=address_of(self.customer))

    def pickup(self) -> str:
        return self._pick("pickup", _PICKUP)

    def hold(self, customer_text: str) -> str:
        """Slow turn: name what is being checked, from what the customer asked."""
        return self._pick("hold:" + str(topic_of(customer_text)), _HOLD[topic_of(customer_text)])

    def interjection(self, said: str) -> str:
        """The customer spoke while the agent works: reassure if they check on us, else acknowledge the addition."""
        if _PRESENCE.search(fold(said or "")):
            return self._pick("still_here", _STILL_HERE)
        return self._pick("noted", _NOTED)

    def unclear(self) -> str:
        return self._pick("unclear", _UNCLEAR)
