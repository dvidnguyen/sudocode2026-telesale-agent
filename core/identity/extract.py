"""Rule-based signals from customer text: phone numbers, names, "someone else is speaking"."""

from __future__ import annotations

import re
import unicodedata

PHONE_RX = re.compile(r"(?<!\d)(?:\+?84|0)([35789]\d{8})(?!\d)")
# Words that follow "là"/"tên" but are not names ("chị là khách cũ").
NOT_NAMES = {
    "khach", "nguoi", "ai", "chong", "vo", "con", "me", "ba", "bo", "ban", "em", "anh", "chi", "co", "chu",
    "nhan", "so", "cua", "nha", "minh", "toi", "day", "do", "nay", "khong", "dung", "roi", "vay",
}
RELATIVES = ("chong", "vo", "con", "me", "ba", "bo", "ban", "em gai", "em trai", "anh trai", "chi gai")


def fold(text: str) -> str:
    """Lowercase, strip Vietnamese diacritics, collapse spaces."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", text).strip()


def find_phones(text: str) -> list[str]:
    """Vietnamese mobile numbers in text, normalized to 0xxxxxxxxx (separators like '.', '-', ' ' allowed)."""
    compact = re.sub(r"(?<=\d)[\s.\-](?=\d)", "", text)
    found = ["0" + m for m in PHONE_RX.findall(compact)]
    return list(dict.fromkeys(found))


def mentions_name(text: str, name: str) -> bool:
    return bool(name) and re.search(rf"\b{re.escape(fold(name))}\b", fold(text)) is not None


def stated_name(text: str) -> str | None:
    """Name the speaker gives for themselves ("chị tên Lan", "anh là Tuấn"), folded; None if absent."""
    t = fold(text)
    for rx in (r"\bten(?: la)? ([a-z]+)", r"\b(?:toi|em|anh|chi|co|chu|minh) la ([a-z]+)"):
        m = re.search(rx, t)
        if m and m.group(1) not in NOT_NAMES:
            return m.group(1)
    return None


def says_relative(text: str) -> bool:
    """Speaker presents as someone's relative ("anh là chồng chị Hoa"); "người nhận là chồng chị" does not count."""
    t = fold(text)
    return re.search(rf"\b(?:toi|em|anh|chi|co|chu|minh|day) la (?:{'|'.join(RELATIVES)})\b", t) is not None
