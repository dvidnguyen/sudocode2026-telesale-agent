"""Agent text → what the TTS reads: chat formatting out, PII tokens in words, numbers / codes / names by TN."""

from __future__ import annotations

import re

from core.speech.tn import normalize

_TOKENS = (
    (re.compile(r"\[ADDRESS_\d+\]"), "địa chỉ mình đã cho em"),
    (re.compile(r"\[PHONE_\d+\]"), "số điện thoại của mình"),
)
_MASKED = re.compile(r"\*{2,}\s?(\d{2,6})")  # guard masks long numbers as ****1234: read the tail digit by digit
_DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()
_WORDS = ((re.compile(r"\bKM\b"), "khuyến mãi"), (re.compile(r"\bSĐT\b"), "số điện thoại"),
          (re.compile(r"\bTP\.?\s?HCM\b"), "thành phố Hồ Chí Minh"))
_MARKUP = re.compile(r"[*_`#>|]+")
_BULLET = re.compile(r"(?m)^\s*(?:[-•+]|\d+[.)])\s+")


def to_spoken(text: str, dialect: str = "bac") -> str:
    """One streamed piece of the reply as plain spoken Vietnamese ("" when nothing is left to say)."""
    out = text
    for rx, words in _TOKENS:
        out = rx.sub(words, out)
    out = _MASKED.sub(lambda m: "đuôi " + " ".join(_DIGITS[int(d)] for d in m.group(1)), out)
    for rx, words in _WORDS:
        out = rx.sub(words, out)
    out = _BULLET.sub("", out)
    out = _MARKUP.sub("", out)
    out = re.sub(r"\s*\n+\s*", ". ", out.strip())  # a list item per line → a pause per item
    out = re.sub(r"([.!?])\s*\.", r"\1", out)
    out = normalize(out, dialect).text  # type: ignore[arg-type]
    return re.sub(r"\s+", " ", out).strip()
