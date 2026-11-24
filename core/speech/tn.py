"""Text normalization before TTS: digits, codes and names become the words a speaker says.

normalize("Giá 5.200.000đ, mã OD600001", "nam").text
    -> "Giá năm triệu hai trăm ngàn, mã ô đê sáu trăm ngàn không trăm lẻ một"
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from core.speech.numbers import Dialect, is_grouped_int, read_digits, read_int, read_number

LEXICON_PATH = Path(__file__).with_name("lexicon.json")
_MARK_BASE = 0xF0000  # placeholder chars from a private-use plane, never digits or letters
_MARK_RE = re.compile("[\U000F0000-\U000FFFFD]")
_NB = r"(?<![\w.,/])"  # no digit, letter or separator right before
_NA = r"(?![\w/]|[.,]\d)"  # no digit, letter or decimal right after


@dataclass(frozen=True)
class Span:
    """One replaced piece: kind (money, phone, order_id, ...), source text, spoken words, parsed value."""

    kind: str
    source: str
    spoken: str
    value: str | int | float | None = None


@dataclass
class TNResult:
    """Normalized text plus every replacement made, in order."""

    text: str
    spans: list[Span] = field(default_factory=list)


@lru_cache(maxsize=1)
def load_lexicon() -> dict:
    """lexicon.json as a dict with keys terms, letters, loanwords."""
    return json.loads(LEXICON_PATH.read_text(encoding="utf-8"))


def _terms_re() -> re.Pattern:
    terms = sorted(load_lexicon()["terms"], key=len, reverse=True)
    return re.compile(r"(?<![\w&])(" + "|".join(re.escape(t) for t in terms) + r")(?![\w&])")


def spell_code(code: str, dialect: Dialect) -> str:
    """Spell an uppercase code. "AIR-2ND-50" -> "a i e rờ hai en đê năm mươi"."""
    terms, letters = load_lexicon()["terms"], load_lexicon()["letters"]
    out: list[str] = []
    for part in code.split("-"):
        if part in terms:
            val = terms[part]
            out.append(normalize(val[0] if isinstance(val, list) else val, dialect).text)
            continue
        for chunk in re.findall(r"\d+|[A-Za-z]", part):
            if chunk.isdigit():
                out.append(read_digits(chunk) if len(chunk) > 3 else read_int(int(chunk), dialect))
            else:
                out.append(letters.get(chunk.upper(), chunk))
    return " ".join(out)


_UNITS = {
    "m²": "mét vuông", "m2": "mét vuông", "ml": "mi li lít", "cm": "xen ti mét", "mm": "mi li mét",
    "dB": "đề xi ben", "W": "oát", "L": "lít", "l": "lít", "g": "gam", "m": "mét", "%": "phần trăm",
}
_KG = {"bac": "cân", "nam": "ký"}


def _money(m: re.Match, d: Dialect) -> Span:
    n = int(m.group(1).replace(".", ""))
    return Span("money", m.group(0), read_int(n, d) if n else "không đồng", n)


def _colloquial_money(m: re.Match, d: Dialect) -> Span:
    """4tr8 -> bốn triệu tám, 4tr890 -> bốn triệu tám trăm chín mươi, 500k -> năm trăm nghìn."""
    if m.group("k"):
        n = int(m.group("k_n"))
        return Span("money", m.group(0), f"{read_int(n, d)} {'ngàn' if d == 'nam' else 'nghìn'}", n * 1000)
    whole, rest = int(m.group("tr_n")), m.group("tr_rest") or ""
    spoken = f"{read_int(whole, d)} triệu"
    value = whole * 1_000_000
    if len(rest) == 1:
        spoken += " " + read_digits(rest)
        value += int(rest) * 100_000
    elif rest:
        tail = int(rest.ljust(3, "0"))
        spoken += " " + read_int(tail, d)
        value += tail * 1000
    return Span("money", m.group(0), spoken, value)


_SCALE_VALUE = {"tỷ": 1_000_000_000, "triệu": 1_000_000, "nghìn": 1000, "ngàn": 1000}


def _scaled_money(m: re.Match, d: Dialect) -> Span:
    """"9 triệu" -> chín triệu, "1,5 triệu" -> một phẩy năm triệu, "500 nghìn" -> năm trăm ngàn (Nam).
    A tail after triệu/tỷ is the next digits said short: "4 triệu 890" = 4.890.000, "4 triệu 6" = 4.600.000."""
    num, scale, tail = m.group(1), m.group(2), m.group(3)
    word = ("ngàn" if d == "nam" else "nghìn") if scale in ("nghìn", "ngàn") else scale
    value = round(float(num.replace(",", ".")) * _SCALE_VALUE[scale])
    spoken = f"{read_number(num, d)} {word}"
    if tail:
        value += int(tail) * _SCALE_VALUE[scale] // 10 ** len(tail)
        spoken += f" {read_int(int(tail), d)}"
    return Span("money", m.group(0), spoken, value)


def _half_money(m: re.Match, d: Dialect) -> Span:
    """"1 triệu rưỡi" -> một triệu rưỡi = 1.500.000."""
    n, scale = int(m.group(1)), m.group(2)
    word = ("ngàn" if d == "nam" else "nghìn") if scale in ("nghìn", "ngàn") else scale
    return Span("money", m.group(0), f"{read_int(n, d)} {word} rưỡi", n * _SCALE_VALUE[scale] + _SCALE_VALUE[scale] // 2)


# Words after a number that make it a count, not the short tail of a price ("2 triệu 3 cái").
_COUNT_WORDS = r"(?:cái|món|máy|đôi|bộ|chiếc|người|tuổi|tháng|ngày|năm|giờ|phút|lần|đơn|sản\s?phẩm)"


def _date(m: re.Match, d: Dialect) -> Span | None:
    day, month, year = int(m.group("day")), int(m.group("month")), m.group("year")
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return None
    spoken = f"{read_int(day, d)} tháng {read_int(month, d)}"
    if year:
        spoken += f" năm {read_int(int(year), d)}"
    return Span("date", m.group(0), spoken, f"{day}/{month}" + (f"/{year}" if year else ""))


def _million_thousand(m: re.Match, d: Dialect) -> Span:
    """"1 triệu 590 ngàn" -> một triệu năm trăm chín mươi ngàn = 1.590.000."""
    big, scale, small = int(m.group(1)), m.group(2), int(m.group(3))
    thousand = "ngàn" if d == "nam" else "nghìn"
    value = big * _SCALE_VALUE[scale] + small * 1000
    return Span("money", m.group(0), f"{read_int(big, d)} {scale} {read_int(small, d)} {thousand}", value)


def _date_range(m: re.Match, d: Dialect) -> Span | None:
    a, b, month = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1 <= a <= 31 and 1 <= b <= 31 and 1 <= month <= 12):
        return None
    return Span("date", m.group(0), f"{read_int(a, d)} đến {read_int(b, d)} tháng {read_int(month, d)}", m.group(0))


def _clock(h: str, mm: str | None, d: Dialect) -> str:
    spoken = f"{read_int(int(h), d)} giờ"
    if mm and int(mm):
        spoken += f" {read_int(int(mm), d)}"
    return spoken


_DAYPART = re.compile(r"\s*(sáng|trưa|chiều|tối|đêm)(?!\w)")


def to_24h(h: int, part: str | None) -> int:
    """Hour on a 24 h clock from a spoken part of day: 7 + tối -> 19, 1 + trưa -> 13, 11 + đêm -> 23."""
    if part in ("chiều", "tối") and h < 12:
        return h + 12
    if part == "trưa" and h <= 3:
        return h + 12
    if part == "đêm" and 6 <= h < 12:
        return h + 12
    return h


def _time(m: re.Match, d: Dialect, unit_word: str = "") -> Span | None:
    """A clock time; value is "HH:MM" on a 24 h clock (looks at "sáng/chiều/tối" right after).
    unit_word keeps "phút" when the source said it."""
    h, mm = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mm > 59:
        return None
    part = _DAYPART.match(m.string, m.end())
    h = to_24h(h, part.group(1) if part else None)
    spoken = _clock(m.group(1), m.group(2), d) + (f" {unit_word}" if unit_word and mm else "")
    return Span("time", m.group(0), spoken, f"{h:02d}:{mm:02d}")  # spoken keeps the 12 h form said


def _unit(m: re.Match, d: Dialect) -> Span:
    num, unit = m.group(1), m.group(2)
    word = _KG[d] if unit == "kg" else _UNITS[unit]
    kind = "area_m2" if unit in ("m²", "m2") else "unit"
    value = float(num.replace(",", ".")) if re.search(r"[.,]", num) else int(num)
    return Span(kind, m.group(0), f"{read_number(num, d)} {word}", value)


def _range(m: re.Match, d: Dialect) -> Span:
    a, b = m.group(1), m.group(2)
    if a == b == "1":
        return Span("number", m.group(0), "một đổi một", None)
    return Span("range", m.group(0), f"{read_number(a, d)} đến {read_number(b, d)}", None)


def _plain_number(m: re.Match, d: Dialect) -> Span:
    s = m.group(0)
    if is_grouped_int(s):  # "1.819.000" (or ASR's "1,819,000") without đ is still a price here
        value = int(re.sub(r"[.,]", "", s))
        return Span("money", s, read_int(value, d), value)
    if s.isdigit() and len(s) >= 7:
        return Span("digits", s, read_digits(s), s)
    return Span("number", s, read_number(s, d), s)


def _rules(d: Dialect) -> list[tuple[re.Pattern, object]]:
    """(pattern, handler) in priority order. A handler returns a Span, or None to leave the match alone."""
    terms = load_lexicon()["terms"]
    def _term_text(term_name: str) -> str:
        val = terms[term_name]
        return val[0] if isinstance(val, list) else val

    return [
        (_terms_re(), lambda m: Span("lexicon", m.group(0), normalize(_term_text(m.group(0)), d).text, m.group(0))),
        (re.compile(r"(?<![\w])(?:OD|OD-|OD\.)\s?(\d{1,3}(?:\.\d{3})+|\d+)(?![\w])", re.I),  # also "OD 600.001", "OD-600001"
         lambda m: Span("order_id", m.group(0), f"ô đê {read_int(int(m.group(1).replace('.', '')), d)}",
                        "OD" + m.group(1).replace(".", ""))),
        (re.compile(r"(?<![\w])(?:[A-Z]+\d*|\d+[A-Z]+)(?:-[A-Z0-9]+)+(?![\w])|(?<![\w])[A-Z]{2,}\d{3,}(?![\w])"),
         lambda m: Span("code", m.group(0), spell_code(m.group(0), d), m.group(0))),
        (re.compile(_NB + r"(\+84[\s.-]?\d{2,3}[\s.-]?\d{3,4}[\s.-]?\d{3,4}|0\d{2,3}[\s.-]?\d{3,4}[\s.-]?\d{3,4})" + _NA),
         lambda m: Span("phone", m.group(0), read_digits(re.sub(r"[\s.-]", "", m.group(0)).replace("+84", "0")),
                        re.sub(r"[\s.-]", "", m.group(0)).replace("+84", "0"))),
        (re.compile(_NB + r"(?P<year>20\d\d)-(?P<month>\d{1,2})-(?P<day>\d{1,2})" + _NA), lambda m: _date(m, d)),  # ISO
        (re.compile(_NB + r"(\d{1,2})\s?(?:[–-]|đến|tới)\s?(\d{1,2})/(\d{1,2})" + _NA), lambda m: _date_range(m, d)),
        (re.compile(_NB + r"(?P<day>\d{1,2})/(?P<month>\d{1,2})(?:/(?P<year>\d{4}))?" + _NA), lambda m: _date(m, d)),
        (re.compile(_NB + r"(?P<day>\d{1,2})\s?tháng\s?(?P<month>\d{1,2})(?:\s?năm\s?(?P<year>\d{4}))?(?!\w)"),
         lambda m: _date(m, d)),  # "22 tháng 10 năm 2026"
        (re.compile(_NB + r"(\d{1,2})\s?[–-]\s?(\d{1,2})\s?(?:h|giờ)(?![\w])"),
         lambda m: Span("time", m.group(0), f"{read_int(int(m.group(1)), d)} đến {_clock(m.group(2), None, d)}", None)),
        (re.compile(_NB + r"(\d{1,2})[:h](\d{2})(?![\w])"), lambda m: _time(m, d)),
        (re.compile(_NB + r"(\d{1,2})h()(?![\w])"), lambda m: _time(m, d)),
        (re.compile(_NB + r"(\d{1,2})\s?giờ(?:\s?(\d{1,2})(\s?phút)?)?(?!\w)"),
         lambda m: _time(m, d, "phút" if m.group(3) else "")),
        (re.compile(_NB + r"(\d{1,3}(?:\.\d{3})+|\d+)\s?(?:đồng|đ|VNĐ|vnđ|VND)(?![\w])"), lambda m: _money(m, d)),
        (re.compile(_NB + r"(?:(?P<tr_n>\d+)\s?tr(?P<tr_rest>\d{1,3})?|(?P<k_n>\d+)(?P<k>k))(?![\w])"),
         lambda m: _colloquial_money(m, d)),
        (re.compile(_NB + r"(\d+)\s?(tỷ|triệu)\s(\d{1,3})\s?(?:nghìn|ngàn)(?!\w)"), lambda m: _million_thousand(m, d)),
        (re.compile(_NB + r"(\d+(?:[.,]\d+)?)\s?(tỷ|triệu)\s(\d{1,3})(?!\w|[.,]\d|\s?(?:%|" + _COUNT_WORDS
                    + r"|nghìn|ngàn|k)(?!\w))"), lambda m: _scaled_money(m, d)),
        (re.compile(_NB + r"(\d+)\s?(tỷ|triệu|nghìn|ngàn)\srưỡi(?!\w)"), lambda m: _half_money(m, d)),
        (re.compile(_NB + r"(\d+(?:[.,]\d+)?)\s?(tỷ|triệu|nghìn|ngàn)()(?!\w)"), lambda m: _scaled_money(m, d)),
        (re.compile(_NB + r"(\d+(?:[.,]\d+)?)\s?(?:m|mét)\s?vuông(?!\w)"),  # ASR: "55m vuông", "20 mét vuông"
         lambda m: Span("area_m2", m.group(0), f"{read_number(m.group(1), d)} mét vuông",
                        float(m.group(1).replace(",", ".")) if re.search(r"[.,]", m.group(1)) else int(m.group(1)))),
        (re.compile(_NB + r"(\d+(?:[.,]\d+)?)\s?(m²|m2|ml|kg|cm|mm|dB|W|L|l|g|m|%)(?![\w²])"), lambda m: _unit(m, d)),
        (re.compile(_NB + r"(\d+(?:[.,]\d+)?)\s?[–-]\s?(\d+(?:[.,]\d+)?)" + _NA), lambda m: _range(m, d)),
        (re.compile(_NB + r"\d+(?:[.,]\d+)*" + _NA), lambda m: _plain_number(m, d)),
    ]


def normalize(text: str, dialect: Dialect = "bac") -> TNResult:
    """Replace numbers, codes and lexicon terms with spoken words. Other text is untouched."""
    spans: list[Span] = []
    work = text
    for pattern, handler in _rules(dialect):
        def _sub(m: re.Match) -> str:
            if _MARK_RE.search(m.group(0)):
                return m.group(0)
            span = handler(m)
            if span is None:
                return m.group(0)
            spans.append(span)
            return chr(_MARK_BASE + len(spans) - 1)
        work = pattern.sub(_sub, work)
    out = _MARK_RE.sub(lambda m: spans[ord(m.group(0)) - _MARK_BASE].spoken, work)
    in_text_order = [spans[ord(c) - _MARK_BASE] for c in _MARK_RE.findall(work)]
    return TNResult(text=re.sub(r"[ \t]+", " ", out).strip(), spans=in_text_order)
