"""Text helpers for the identify step: phone numbers (regex) and PII masking before a decider call."""

from __future__ import annotations

import re
import unicodedata

# Vietnamese mobile number; single '.', '-' or ' ' allowed between digits ("0994.893.949", "+84 994 893 949").
PHONE_RX = re.compile(r"(?<!\d)(?:\+?84|0)[\s.\-]?[35789](?:[\s.\-]?\d){8}(?!\d)")
LONG_NUMBER_RX = re.compile(r"(?<!\d)\d(?:[\s.\-]?\d){8,}(?!\d)")  # CCCD, bank account...
# Words that may stand right before a person's name.
NAME_LEAD = r"(?:co|chi|anh|em|chu|bac|ba|ong|di|me|bo|la|ten|minh|toi)"
NAME_TAIL = {"day", "ne", "nha", "a", "oi"}  # words that may follow a name
TOKEN_RX = re.compile(r"\[(PHONE|ADDRESS)_(\d+)\]")  # PII vault tokens (core/agent/pii.py)


def fold(text: str) -> str:
    """Lowercase, strip Vietnamese diacritics, collapse spaces."""
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"\s+", " ", text).strip()


def has_diacritics(text: str) -> bool:
    return fold(text) != re.sub(r"\s+", " ", text.lower()).strip()


def find_phones(text: str) -> list[str]:
    """Vietnamese mobile numbers in text, normalized to 0xxxxxxxxx."""
    found = []
    for m in PHONE_RX.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        found.append("0" + digits[2:] if digits.startswith("84") else digits)
    return list(dict.fromkeys(found))


def _mask_name(text: str, name: str, label: str) -> str:
    """Replace `name` with `label` only where it reads as a person's name.

    Match: exact (case-insensitive) when the text has diacritics, so "dùng" never matches "Dung";
    diacritic-insensitive otherwise. Name context: capitalized, after a pronoun/"là"/"tên",
    before "đây"/"nè", or the whole message. "dung tích", "nội dung" stay as they are.
    """
    exact = has_diacritics(text)
    words = text.split()
    for i, word in enumerate(words):
        core = word.strip(".,!?")
        if (core.lower() != name.lower()) if exact else (fold(core) != fold(name)):
            continue
        prev = fold(words[i - 1]).strip(".,!?") if i > 0 else ""
        nxt = fold(words[i + 1]).strip(".,!?") if i + 1 < len(words) else ""
        if len(words) == 1 or core[:1].isupper() or re.fullmatch(NAME_LEAD, prev) or nxt in NAME_TAIL:
            words[i] = word.replace(core, label)
    return " ".join(words)


def mask(text: str, names: dict[str, str], phones: list[str]) -> str:
    """`names` = {"Loan": "[A]", ...}; phones → [PHONE_1], [PHONE_2]...; other long numbers → [NUMBER]."""
    for m in reversed(list(PHONE_RX.finditer(text))):
        digits = re.sub(r"\D", "", m.group())
        phone = "0" + digits[2:] if digits.startswith("84") else digits
        label = f"[PHONE_{phones.index(phone) + 1}]" if phone in phones else "[PHONE]"
        text = text[: m.start()] + label + text[m.end():]
    text = LONG_NUMBER_RX.sub("[NUMBER]", text)
    for name, label in names.items():
        text = _mask_name(text, name, label)
    return text


def tokens_in(text: str) -> list[str]:
    """PII vault tokens in order of first appearance."""
    return list(dict.fromkeys(m.group() for m in TOKEN_RX.finditer(text)))


def phones_in(text: str, vault: dict | None) -> list[str]:
    """Real phone numbers the tokens in `text` stand for, in order of appearance."""
    vault = vault or {}
    return [vault[t] for t in tokens_in(text) if t.startswith("[PHONE_") and t in vault]
