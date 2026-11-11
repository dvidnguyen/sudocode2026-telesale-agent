from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")

_DIGITS: dict[str, int] = {
    "không": 0, "dzo": 0, "dô": 0, "linh": 0, "lẻ": 0,
    "một": 1, "mốt": 1,
    "hai": 2,
    "ba": 3,
    "bốn": 4, "tư": 4,
    "năm": 5, "lăm": 5,
    "sáu": 6,
    "bảy": 7,
    "tám": 8,
    "chín": 9,
}

_NUM_WORDS = (
    "không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|"
    "mười|mươi|chục|trăm|linh|lẻ|nghìn|ngàn|k|triệu|củ|tỷ|ti|rưỡi"
)


def _words_to_digits_phone(text: str) -> str:
    tokens = re.split(r"\s+", text.strip().lower())
    digits: list[str] = []
    for tok in tokens:
        if tok.isdigit():
            digits.append(tok)
        elif tok in _DIGITS:
            digits.append(str(_DIGITS[tok]))
        elif tok in {"o", "ô", "dzo", "dô"}:
            digits.append("0")
    return "".join(digits)


def parse_under_thousand(text: str) -> int | None:
    """Parse words representing 0..999, including colloquial forms like 'hai trăm bốn chín' (249)."""
    tokens = text.lower().strip().split()
    if not tokens:
        return None

    # All digits: e.g. "hai bốn chín" -> 249
    if all(t in _DIGITS or t.isdigit() for t in tokens):
        val = 0
        for t in tokens:
            d = int(t) if t.isdigit() else _DIGITS[t]
            val = val * 10 + d
        return val

    total = 0
    hundreds = 0
    i = 0
    n = len(tokens)

    # 1. Look for 'trăm'
    if "trăm" in tokens:
        idx = tokens.index("trăm")
        h_toks = tokens[:idx]
        if not h_toks:
            hundreds = 100
        else:
            h_val = parse_under_thousand(" ".join(h_toks))
            if h_val is None:
                return None
            hundreds = h_val * 100
        total += hundreds
        tokens = tokens[idx + 1 :]
        if not tokens:
            return total

    # Now parse remainder (0..99)
    # Could be:
    # - "linh năm" / "lẻ năm" -> 5
    # - "chín mươi" / "chín chục" -> 90
    # - "bốn mươi lăm" -> 45
    # - "mười lăm" -> 15
    # - "bốn chín" -> 49 (colloquial shortcut)
    # - "năm" -> 5
    if not tokens:
        return total

    if tokens[0] in {"linh", "lẻ"}:
        tokens = tokens[1:]
        if not tokens:
            return total

    rem_text = " ".join(tokens)
    rem_val = _parse_two_digit(tokens)
    if rem_val is not None:
        return total + rem_val
    return None


def _parse_two_digit(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    if len(tokens) == 1:
        t = tokens[0]
        if t.isdigit():
            return int(t)
        if t in _DIGITS:
            return _DIGITS[t]
        if t in {"mười", "chục"}:
            return 10
        return None

    if len(tokens) == 2:
        t0, t1 = tokens[0], tokens[1]
        # "mười hai" -> 12, "mười lăm" -> 15
        if t0 == "mười":
            d1 = int(t1) if t1.isdigit() else _DIGITS.get(t1)
            return 10 + d1 if d1 is not None else None
        # "chín mươi" -> 90, "năm chục" -> 50
        if t1 in {"mươi", "chục"}:
            d0 = int(t0) if t0.isdigit() else _DIGITS.get(t0)
            return d0 * 10 if d0 is not None else None
        # Colloquial two digits: "bốn chín" -> 49, "hai năm" -> 25
        d0 = int(t0) if t0.isdigit() else _DIGITS.get(t0)
        d1 = int(t1) if t1.isdigit() else _DIGITS.get(t1)
        if d0 is not None and d1 is not None:
            return d0 * 10 + d1

    if len(tokens) == 3 and tokens[1] in {"mươi", "chục"}:
        # "chín mươi lăm" -> 95
        d0 = int(tokens[0]) if tokens[0].isdigit() else _DIGITS.get(tokens[0])
        d2 = int(tokens[2]) if tokens[2].isdigit() else _DIGITS.get(tokens[2])
        if d0 is not None and d2 is not None:
            return d0 * 10 + d2

    return None


def parse_spoken_number(text: str) -> int | None:
    """Accurately parse full Vietnamese spoken numbers including billions, millions, thousands, and colloquialisms."""
    text = text.lower().strip()
    text = re.sub(r"[,\.]", "", text)
    if text.isdigit():
        return int(text)

    # 1. k-suffix: "hai trăm bốn chín k" -> 249 * 1000 = 249.000
    m_k = re.fullmatch(r"(.+?)\s*k", text)
    if m_k:
        sub_val = parse_spoken_number(m_k.group(1))
        return sub_val * 1000 if sub_val is not None else None

    # 2. rưỡi: "hai triệu rưỡi" -> 2.500.000
    if text.endswith("rưỡi"):
        base_part = text[:-4].strip()
        base_val = parse_spoken_number(base_part)
        if base_val is not None:
            if base_val >= 1_000_000 and base_val % 1_000_000 == 0:
                return base_val + 500_000
            if base_val >= 1000 and base_val % 1000 == 0:
                return base_val + 500
            if base_val >= 100 and base_val % 100 == 0:
                return base_val + 50
            return int(base_val * 1.5)

    tokens = text.split()

    # 3. Tỷ (Billions)
    if "tỷ" in tokens or "ti" in tokens:
        ty_word = "tỷ" if "tỷ" in tokens else "ti"
        idx = tokens.index(ty_word)
        high = parse_spoken_number(" ".join(tokens[:idx])) if tokens[:idx] else 1
        low = parse_spoken_number(" ".join(tokens[idx + 1 :])) if tokens[idx + 1 :] else 0
        if high is not None and low is not None:
            return high * 1_000_000_000 + low

    # 4. Triệu / Củ (Millions)
    # E.g. "bốn triệu tám trăm chín mươi" -> high=4, low=890 => 4.890.000
    if "triệu" in tokens or "củ" in tokens:
        m_word = "triệu" if "triệu" in tokens else "củ"
        idx = tokens.index(m_word)
        high = parse_spoken_number(" ".join(tokens[:idx])) if tokens[:idx] else 1
        rem_tokens = tokens[idx + 1 :]
        if not rem_tokens:
            return high * 1_000_000 if high is not None else None

        # Check if remainder has thousands
        if any(t in {"nghìn", "ngàn", "k"} for t in rem_tokens):
            low = parse_spoken_number(" ".join(rem_tokens))
            return high * 1_000_000 + low if high is not None and low is not None else None

        # Colloquial million remainder: "tám trăm chín mươi" (means 890.000)
        low = parse_under_thousand(" ".join(rem_tokens))
        if low is not None:
            # If low < 1000, in million context it scales by 1000: 4tr 890 -> 4.890.000
            scaled_low = low * 1000 if low < 1000 else low
            return high * 1_000_000 + scaled_low if high is not None else None

    # 5. Nghìn / Ngàn (Thousands)
    if "nghìn" in tokens or "ngàn" in tokens:
        k_word = "nghìn" if "nghìn" in tokens else "ngàn"
        idx = tokens.index(k_word)
        high = parse_spoken_number(" ".join(tokens[:idx])) if tokens[:idx] else 1
        low = parse_under_thousand(" ".join(tokens[idx + 1 :])) if tokens[idx + 1 :] else 0
        if high is not None and low is not None:
            return high * 1000 + low

    # 6. Under thousand
    return parse_under_thousand(text)


def format_vnd_currency(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")


@dataclass(frozen=True)
class ITNTransformation:
    category: str
    original: str
    transformed: str
    value: Any = None


@dataclass(frozen=True)
class StructuredITNResult:
    text: str
    transformations: tuple[ITNTransformation, ...] = ()


_PHONE_PREFIX_RE = re.compile(
    r"\b(?:số\s+điện\s+thoại|sđt|sdt|hotline|liên\s+(?:hệ|nhau)\s+qua\s+số|gọi\s+(?:cho\s+em|vào\s+số|qua\s+số|số)?)\s*"
    r"[:\-]?\s*"
    r"(?P<digits>(?:(?:" + _NUM_WORDS + r"|\d)\s*){9,11})\b",
    re.IGNORECASE,
)

_DAY_MAPPING = {
    "hôm nay": 0,
    "nay": 0,
    "ngày mai": 1,
    "mai": 1,
    "ngày kia": 2,
    "mốt": 2,
    "ngày kìa": 3,
}

_RELATIVE_DATE_RE = re.compile(
    r"\b(?P<rel>ngày\s+mai|hôm\s+nay|ngày\s+kia|ngày\s+kìa|mai|mốt)\b",
    re.IGNORECASE,
)

_DATE_WORDS = "không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|mười|mươi|linh|lẻ"
_DATE_NUM = rf"(?:\d{{1,2}}|(?:{_DATE_WORDS})(?:\s+(?:{_DATE_WORDS})){{0,2}})"

_DATE_FULL_RE = re.compile(
    rf"\b(?:ngày\s+)?(?P<day>{_DATE_NUM})\s+tháng\s+(?P<month>{_DATE_NUM})"
    r"(?:\s+năm\s+(?P<year>\d{4}))?\b",
    re.IGNORECASE,
)

_TIME_EXPR_RE = re.compile(
    r"\b(?P<hour>\d{1,2}|" + _NUM_WORDS + r")\s*(?:giờ|h)"
    r"(?:\s*(?P<min>\d{1,2}|" + _NUM_WORDS + r")(?:\s*phút)?)?"
    r"(?:\s*(?P<period>sáng|trưa|chiều|tối|đêm))?\b",
    re.IGNORECASE,
)

_QUANTITY_RE = re.compile(
    r"\b(?P<action>mua|lấy|đặt|chốt|giao|thêm|bớt|gửi)\s+"
    r"(?P<qty>[a-z0-9\s]+?)\s+"
    r"(?P<unit>sản\s*phẩm|sp|cái|chiếc|bộ|hộp|combo|đôi|bình|máy|gói)\b",
    re.IGNORECASE,
)


class StructuredITN:
    def __init__(self, reference_datetime: datetime | None = None) -> None:
        self.ref_dt = reference_datetime or datetime.now(VIETNAM_TZ)
        if self.ref_dt.tzinfo is None:
            self.ref_dt = self.ref_dt.replace(tzinfo=VIETNAM_TZ)

    def normalize(self, text: str) -> StructuredITNResult:
        if not text or not text.strip():
            return StructuredITNResult(text=text)

        trans: list[ITNTransformation] = []
        current = text

        # 1. Phone number
        current = self._normalize_phones(current, trans)

        # 2. Date and callback
        current = self._normalize_dates(current, trans)

        # 3. Currency / Money (BTC core test cases)
        current = self._normalize_money(current, trans)

        # 4. Quantity
        current = self._normalize_quantities(current, trans)

        return StructuredITNResult(text=current, transformations=tuple(trans))

    def _normalize_phones(self, text: str, trans: list[ITNTransformation]) -> str:
        def _replace_phone(m: re.Match) -> str:
            raw_digits = m.group("digits")
            norm_digits = _words_to_digits_phone(raw_digits)
            if len(norm_digits) in {10, 11} and norm_digits.startswith("0"):
                full_span = m.group(0)
                lead = full_span[: m.start("digits") - m.start(0)]
                replaced = f"{lead}{norm_digits}"
                trans.append(
                    ITNTransformation(
                        category="phone_number",
                        original=full_span.strip(),
                        transformed=replaced.strip(),
                        value=norm_digits,
                    )
                )
                return replaced
            return m.group(0)

        return _PHONE_PREFIX_RE.sub(_replace_phone, text)

    def _normalize_dates(self, text: str, trans: list[ITNTransformation]) -> str:
        # Date full: e.g. "ngày 12 tháng 11", "mười hai tháng mười một"
        def _replace_date_full(m: re.Match) -> str:
            d_raw = m.group("day").strip()
            m_raw = m.group("month").strip()
            y_raw = m.group("year")

            d_val = parse_spoken_number(d_raw)
            m_val = parse_spoken_number(m_raw)

            if d_val and m_val and 1 <= d_val <= 31 and 1 <= m_val <= 12:
                year = int(y_raw) if y_raw else self.ref_dt.year
                formatted = f"{d_val:02d}/{m_val:02d}/{year}" if y_raw else f"{d_val:02d}/{m_val:02d}"
                trans.append(
                    ITNTransformation(
                        category="date",
                        original=m.group(0),
                        transformed=formatted,
                        value=f"{year}-{m_val:02d}-{d_val:02d}",
                    )
                )
                return formatted
            return m.group(0)

        text = _DATE_FULL_RE.sub(_replace_date_full, text)

        # Relative dates: "ngày mai", "hôm nay", "ngày kia"
        def _replace_rel_date(m: re.Match) -> str:
            rel = m.group("rel").lower().strip()
            if rel in _DAY_MAPPING:
                delta = _DAY_MAPPING[rel]
                target_date = self.ref_dt + timedelta(days=delta)
                fmt = target_date.strftime("%d/%m/%Y")
                trans.append(
                    ITNTransformation(
                        category="relative_date",
                        original=m.group(0),
                        transformed=fmt,
                        value=target_date.strftime("%Y-%m-%d"),
                    )
                )
                return fmt
            return m.group(0)

        text = _RELATIVE_DATE_RE.sub(_replace_rel_date, text)

        # Clock Time: "9 giờ sáng", "15 giờ 30"
        def _replace_time(m: re.Match) -> str:
            h_raw = m.group("hour").strip()
            min_raw = m.group("min")
            period = m.group("period")

            h_val = parse_spoken_number(h_raw)
            min_val = parse_spoken_number(min_raw) if min_raw else 0
            if min_val is None:
                min_val = 0

            if h_val is not None and 0 <= h_val <= 24 and 0 <= min_val < 60:
                if period:
                    p = period.lower()
                    if p in {"chiều", "tối", "đêm"} and h_val < 12:
                        h_val += 12
                formatted = f"{h_val:02d}:{min_val:02d}"
                trans.append(
                    ITNTransformation(
                        category="time",
                        original=m.group(0),
                        transformed=formatted,
                        value=formatted,
                    )
                )
                return formatted
            return m.group(0)

        text = _TIME_EXPR_RE.sub(_replace_time, text)
        return text

    def _normalize_money(self, text: str, trans: list[ITNTransformation]) -> str:
        # 1. Million expressions: "bốn triệu tám trăm chín mươi" -> 4.890.000
        # Matches e.g. "bốn triệu tám trăm chín mươi", "hai triệu rưỡi", "năm triệu"
        _MILLION_PATTERN = re.compile(
            r"\b(?P<m>(?:(?:" + _NUM_WORDS + r"|\d+)\s+)+(?:triệu|củ)(?:\s+(?:" + _NUM_WORDS + r"|\d+)(?:\s+(?:" + _NUM_WORDS + r"|\d+))*)?)\b",
            re.IGNORECASE,
        )

        def _rep_million(m: re.Match) -> str:
            expr = m.group("m").strip()
            val = parse_spoken_number(expr)
            if val is not None and val >= 1_000_000:
                fmt = format_vnd_currency(val)
                trans.append(
                    ITNTransformation(
                        category="currency",
                        original=expr,
                        transformed=fmt,
                        value=val,
                    )
                )
                return fmt
            return m.group(0)

        text = _MILLION_PATTERN.sub(_rep_million, text)

        # 2. k expressions: "hai trăm bốn chín k" -> 249.000, "500k" -> 500.000
        _K_PATTERN = re.compile(
            r"\b(?P<k>(?:(?:" + _NUM_WORDS + r"|\d+)\s*)+k)\b",
            re.IGNORECASE,
        )

        def _rep_k(m: re.Match) -> str:
            expr = m.group("k").strip()
            val = parse_spoken_number(expr)
            if val is not None and val > 0:
                fmt = format_vnd_currency(val)
                trans.append(
                    ITNTransformation(
                        category="currency",
                        original=expr,
                        transformed=fmt,
                        value=val,
                    )
                )
                return fmt
            return m.group(0)

        text = _K_PATTERN.sub(_rep_k, text)

        # 3. Explicit thousand words: "năm trăm nghìn (đồng)" -> 500.000 (đồng)
        _THOUSAND_PATTERN = re.compile(
            r"\b(?P<th>(?:(?:" + _NUM_WORDS + r"|\d+)\s+)+(?:nghìn|ngàn)(?:\s+(?:đồng|đ|vnd|vnđ))?)\b",
            re.IGNORECASE,
        )

        def _rep_thousand(m: re.Match) -> str:
            expr = m.group("th").strip()
            clean_expr = re.sub(r"\s*(?:đồng|đ|vnd|vnđ)$", "", expr, flags=re.IGNORECASE).strip()
            val = parse_spoken_number(clean_expr)
            if val is not None and val >= 1000:
                fmt = format_vnd_currency(val)
                trans.append(
                    ITNTransformation(
                        category="currency",
                        original=expr,
                        transformed=fmt,
                        value=val,
                    )
                )
                return fmt
            return m.group(0)

        text = _THOUSAND_PATTERN.sub(_rep_thousand, text)
        return text

    def _normalize_quantities(self, text: str, trans: list[ITNTransformation]) -> str:
        def _replace_qty(m: re.Match) -> str:
            action = m.group("action")
            qty_raw = m.group("qty").strip()
            unit = m.group("unit")

            val = parse_spoken_number(qty_raw)
            if val is not None and 1 <= val <= 1000:
                replaced = f"{action} {val} {unit}"
                trans.append(
                    ITNTransformation(
                        category="quantity",
                        original=m.group(0),
                        transformed=replaced,
                        value=val,
                    )
                )
                return replaced
            return m.group(0)

        return _QUANTITY_RE.sub(_replace_qty, text)
