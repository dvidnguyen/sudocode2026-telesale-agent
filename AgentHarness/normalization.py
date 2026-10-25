"""Deterministic Vietnamese text normalization; no model calls or I/O."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, timedelta

PHONE = re.compile(r"(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d)")
MONEY_SUFFIX = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(triệu|tr|nghìn|ngàn|k)\b", re.I)


def expand_money(match: re.Match) -> str:
    value = float(match[1].replace(",", "."))
    scale = 1_000_000 if match[2].lower() in {"triệu", "tr"} else 1_000
    return str(int(value * scale))


def spoken_money(text):
    numbers = {
        "không": 0,
        "một": 1,
        "mốt": 1,
        "hai": 2,
        "ba": 3,
        "bốn": 4,
        "tư": 4,
        "năm": 5,
        "lăm": 5,
        "sáu": 6,
        "bảy": 7,
        "tám": 8,
        "chín": 9,
    }

    def small(words):
        total, digit = 0, 0
        for w in words:
            if w in numbers:
                digit = numbers[w]
            elif w == "trăm":
                total += digit * 100
                digit = 0
            elif w == "mươi":
                total += digit * 10
                digit = 0
            elif w == "mười":
                total += 10
                digit = 0
        return total + digit

    def convert(match):
        words = match[0].lower().split()
        total, start, last_scale = 0, 0, 1
        for i, word in enumerate(words):
            if word in ("triệu", "nghìn", "ngàn"):
                scale = 1000000 if word == "triệu" else 1000
                total += small(words[start:i]) * scale
                last_scale, start = scale, i + 1
        trailing = small(words[start:])
        # BTC ITN example: “bốn triệu tám trăm chín mươi” means 4,890,000.
        if trailing and last_scale == 1000000:
            trailing *= 1000
        return str(total + trailing)

    words = "|".join(numbers) + "|trăm|mười|mươi|lẻ|linh|triệu|nghìn|ngàn"
    pattern = rf"\b(?:{words})(?:\s+(?:{words}))*\b"
    return re.sub(
        pattern,
        lambda m: convert(m) if re.search(r"triệu|nghìn|ngàn", m[0]) else m[0],
        text,
        flags=re.I,
    )


def normalize(text: str, on: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = MONEY_SUFFIX.sub(expand_money, text)
    replacements = {
        "sp": "sản phẩm",
        "bn": "bao nhiêu",
        "ko": "không",
        "kh": "không",
        "k": "không",
        "đc": "được",
        "sdt": "số điện thoại",
    }
    for word, replacement in replacements.items():
        text = re.sub(rf"\b{word}\b", replacement, text, flags=re.I)
    text = PHONE.sub(
        lambda m: (
            "0" + re.sub(r"\D", "", m.group())[2:]
            if m.group().startswith("+84")
            else re.sub(r"\D", "", m.group())
        ),
        text,
    )
    # Deterministic, bounded ITN; ambiguous expressions are deliberately left alone.
    digits = {
        "không": "0",
        "một": "1",
        "hai": "2",
        "ba": "3",
        "bốn": "4",
        "năm": "5",
        "sáu": "6",
        "bảy": "7",
        "tám": "8",
        "chín": "9",
    }
    sequence = r"(?:không|một|hai|ba|bốn|năm|sáu|bảy|tám|chín)"
    text = re.sub(
        rf"\b{sequence}(?:\s+{sequence}){{9}}\b",
        lambda m: "".join(digits[w] for w in m[0].split()),
        text,
    )
    text = spoken_money(text)
    for label, delta in (("ngày mai", 1), ("ngày kia", 2), ("hôm nay", 0)):
        text = re.sub(
            label,
            (date.fromisoformat(on) + timedelta(days=delta)).isoformat(),
            text,
            flags=re.I,
        )
    return " ".join(text.split())
