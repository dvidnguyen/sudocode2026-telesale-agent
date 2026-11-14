from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from core.normalization.schemas import NormalizationEvent


_DIGITS = {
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
_NUMBER_WORDS = (
    "không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín|"
    "mười|mươi|trăm|linh|lẻ|nghìn|ngàn|triệu|tỷ|rưỡi"
)
_NUMBER_ATOM = rf"(?:\d+(?:[.,]\d+)*|{_NUMBER_WORDS})"
_NUMBER_SEQUENCE = rf"{_NUMBER_ATOM}(?:\s+{_NUMBER_ATOM})*"
_DATE_NUMBER_ATOM = rf"(?!năm\s+\d{{4}}\b){_NUMBER_ATOM}"
_DATE_NUMBER_SEQUENCE = rf"{_DATE_NUMBER_ATOM}(?:\s+{_DATE_NUMBER_ATOM})*"
_NUMBER_TOKEN_RE = re.compile(
    rf"(?<!\w){_NUMBER_SEQUENCE}(?!\w)", re.IGNORECASE
)
_CURRENCY_UNIT_RE = re.compile(
    r"(?P<amount>" + _NUMBER_SEQUENCE + r")\s*(?P<unit>đồng|vnđ|vnd|k|đ)\b",
    re.IGNORECASE,
)
_CURRENCY_CUE_RE = re.compile(
    r"\b(?P<cue>giá|tiền|ngân sách|chi phí|báo giá)\s+"
    r"(?P<amount>" + _NUMBER_SEQUENCE + r")"
    r"(?=\s|[!?;:]|,(?!\d)|\.(?!\d)|$)"
    r"(?!\s*(?:đồng|vnđ|vnd|đ)\b)",
    re.IGNORECASE,
)
_CURRENCY_RUOI_RE = re.compile(
    r"\b(?P<amount>" + _NUMBER_SEQUENCE + r"\s+rưỡi)\b", re.IGNORECASE
)
_PHONE_CUE_RE = re.compile(
    r"\b(?:số điện thoại|sđt|hotline|số này(?: là)?|"
    r"số của (?:anh|chị|em|khách))\s+"
    r"(?P<digits>(?:không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín)"
    r"(?:\s+(?:không|một|mốt|hai|ba|bốn|tư|năm|lăm|sáu|bảy|tám|chín)){8,10})",
    re.IGNORECASE,
)
_DATE_RE = re.compile(
    rf"\b(?P<day>{_DATE_NUMBER_SEQUENCE})\s+tháng\s+"
    rf"(?P<month>{_DATE_NUMBER_SEQUENCE})"
    r"(?:\s+năm\s+(?P<year>\d{4}))?\b",
    re.IGNORECASE,
)
_TIME_RE = re.compile(
    rf"\b(?P<hour>{_NUMBER_SEQUENCE})\s+giờ"
    rf"(?:\s+(?P<minute>{_NUMBER_SEQUENCE}))?\b",
    re.IGNORECASE,
)
_MEASUREMENT_RE = re.compile(
    rf"\b(?P<amount>{_NUMBER_SEQUENCE})\s+"
    r"(?P<unit>ki\s*lô\s*gam|kilôgam|kilogram|kg|xen\s*ti\s*mét|"
    r"xăng\s*ti\s*mét|centimet|cm|mét\s*vuông|mét\s*khối|m2|m3)\b",
    re.IGNORECASE,
)
_MEASUREMENT_UNITS = {
    "ki lô gam": "kg",
    "kilôgam": "kg",
    "kilogram": "kg",
    "kg": "kg",
    "xen ti mét": "cm",
    "xăng ti mét": "cm",
    "centimet": "cm",
    "cm": "cm",
    "mét vuông": "m²",
    "mét khối": "m³",
    "m2": "m²",
    "m3": "m³",
}


@dataclass(frozen=True)
class ITNOutput:
    text: str
    events: tuple[NormalizationEvent, ...] = ()
    warnings: tuple[str, ...] = ()


def normalize_itn(text: str) -> ITNOutput:
    events: list[NormalizationEvent] = []
    warnings: list[str] = []
    protected: list[tuple[str, str]] = []

    text = _replace_matches(
        text, _PHONE_CUE_RE, _normalize_phone, events, warnings, protected
    )
    text = _replace_matches(text, _DATE_RE, _normalize_date, events, warnings, protected)
    text = _replace_matches(text, _TIME_RE, _normalize_time, events, warnings, protected)
    text = _replace_matches(
        text, _MEASUREMENT_RE, _normalize_measurement, events, warnings, protected
    )
    text = _replace_matches(
        text, _CURRENCY_RUOI_RE, _normalize_currency_cue, events, warnings, protected
    )
    text = _replace_matches(
        text, _CURRENCY_UNIT_RE, _normalize_currency_unit, events, warnings, protected
    )
    text = _replace_matches(
        text, _CURRENCY_CUE_RE, _normalize_currency_cue, events, warnings, protected
    )
    text = _replace_matches(
        text, _NUMBER_TOKEN_RE, _normalize_number, events, warnings, protected
    )
    for token, original in protected:
        text = text.replace(token, original)
    return ITNOutput(text, tuple(events), tuple(dict.fromkeys(warnings)))


def parse_vietnamese_integer(text: str) -> int | None:
    normalized = unicodedata.normalize("NFC", text).lower().strip()
    if not normalized:
        return None
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+|\d+", normalized):
        return int(re.sub(r"[.,]", "", normalized))
    return _parse_number_words(normalized.split())


def _replace_matches(
    text: str,
    pattern: re.Pattern[str],
    converter,
    events: list[NormalizationEvent],
    warnings: list[str],
    protected: list[tuple[str, str]],
) -> str:
    def replace(match: re.Match[str]) -> str:
        converted, event_type, warning = converter(match)
        if warning:
            warnings.append(warning)
        if converted is None and warning:
            token = f"\ue000ITN{len(protected)}\ue001"
            while token in text:
                token += "\ue002"
            protected.append((token, match.group()))
            return token
        if converted is None or converted == match.group():
            return match.group()
        events.append(
            NormalizationEvent(event_type, match.group(), converted)
        )
        return converted

    return pattern.sub(replace, text)


def _normalize_phone(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    digits = "".join(str(_DIGITS[word.lower()]) for word in match["digits"].split())
    if len(digits) not in {9, 10, 11} or not digits.startswith("0"):
        return None, "phone_itn", "ambiguous_phone_number"
    prefix = match.group()[: match.start("digits") - match.start()]
    return f"{prefix}{digits}", "phone_itn", None


def _normalize_date(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    day = parse_vietnamese_integer(match["day"])
    month = parse_vietnamese_integer(match["month"])
    if day is None or month is None or not 1 <= day <= 31 or not 1 <= month <= 12:
        return None, "date_itn", "ambiguous_or_invalid_date"
    year = match["year"]
    return f"{day}/{month}/{year}" if year else f"{day}/{month}", "date_itn", None


def _normalize_time(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    hour = parse_vietnamese_integer(match["hour"])
    minute_text = match["minute"]
    minute = parse_vietnamese_integer(minute_text) if minute_text else 0
    if hour is None or minute is None or not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None, "time_itn", "ambiguous_or_invalid_time"
    return f"{hour:02d}:{minute:02d}", "time_itn", None


def _normalize_measurement(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    amount = parse_vietnamese_integer(match["amount"])
    unit_key = re.sub(r"\s+", " ", match["unit"].lower()).strip()
    unit = _MEASUREMENT_UNITS.get(unit_key)
    if amount is None or unit is None:
        return None, "measurement_itn", "ambiguous_measurement"
    return f"{amount} {unit}", "measurement_itn", None


def _normalize_currency_unit(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    amount = _parse_currency_amount(match["amount"], match["unit"])
    if amount is None:
        return None, "currency_itn", "ambiguous_currency_amount"
    return f"{_format_vnd(amount)} đồng", "currency_itn", None


def _normalize_currency_cue(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    amount = _parse_currency_amount(match["amount"], None)
    if amount is None:
        return None, "currency_itn", "ambiguous_currency_amount"
    cue = match.groupdict().get("cue")
    prefix = f"{cue} " if cue else ""
    return f"{prefix}{_format_vnd(amount)} đồng", "currency_itn", None


def _parse_currency_amount(amount_text: str, unit: str | None) -> int | None:
    tokens = unicodedata.normalize("NFC", amount_text).lower().split()
    numeric = re.fullmatch(r"\d+(?:[.,]\d+)*", amount_text.strip())
    if numeric:
        value = parse_vietnamese_integer(amount_text)
        if value is None:
            return None
        if unit and unit.lower() == "k":
            value *= 1_000
    elif unit and unit.lower() == "k":
        value = _parse_number_words(tokens)
        return value * 1_000 if value is not None else None
    elif "rưỡi" in tokens:
        scale_index = next(
            (index for index, token in enumerate(tokens) if token in {"tỷ", "triệu", "nghìn", "ngàn"}),
            None,
        )
        if scale_index is None or tokens[-1] != "rưỡi":
            return None
        scale = {"tỷ": 1_000_000_000, "triệu": 1_000_000, "nghìn": 1_000, "ngàn": 1_000}[
            tokens[scale_index]
        ]
        base = _parse_number_words(tokens[:scale_index]) if scale_index else 1
        if base is None or tokens[scale_index + 1 : -1]:
            return None
        value = base * scale + scale // 2
    else:
        value = _parse_number_words(tokens)
        if value is None:
            return None
        if unit is None and "triệu" in tokens and not any(
            token in {"nghìn", "ngàn"} for token in tokens
        ):
            scale_index = tokens.index("triệu")
            remainder = _parse_under_thousand(tokens[scale_index + 1 :])
            if remainder is not None and scale_index < len(tokens) - 1:
                prefix = _parse_number_words(tokens[: scale_index + 1])
                if prefix is not None:
                    value = prefix + remainder * 1_000
    if unit and unit.lower() in {"nghìn", "ngàn"}:
        value *= 1_000
    elif unit and unit.lower() in {"triệu"}:
        value *= 1_000_000
    elif unit and unit.lower() in {"tỷ"}:
        value *= 1_000_000_000
    return value


def _parse_number_words(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    if "rưỡi" in tokens:
        return None
    scales = {"tỷ": 1_000_000_000, "triệu": 1_000_000, "nghìn": 1_000, "ngàn": 1_000}
    total = 0
    group: list[str] = []
    previous_scale = float("inf")
    for token in tokens:
        if token not in scales:
            group.append(token)
            continue
        scale = scales[token]
        if scale >= previous_scale:
            return None
        value = _parse_under_thousand(group) if group else 1
        if value is None:
            return None
        total += value * scale
        group.clear()
        previous_scale = scale
    remainder = _parse_under_thousand(group) if group else 0
    return None if remainder is None else total + remainder


def _parse_under_thousand(tokens: list[str]) -> int | None:
    tokens = [token for token in tokens if token not in {"linh", "lẻ"}]
    if not tokens:
        return 0
    if "trăm" in tokens:
        if tokens.count("trăm") != 1:
            return None
        index = tokens.index("trăm")
        hundreds = _parse_digit(tokens[index - 1]) if index else 1
        if hundreds is None or index > 1:
            return None
        suffix = tokens[index + 1 :]
        if not suffix:
            return hundreds * 100
        if len(suffix) == 2 and all(_parse_digit(token) is not None for token in suffix):
            tens, ones = (_parse_digit(token) for token in suffix)
            remainder = tens * 10 + ones if tens else ones
        else:
            remainder = _parse_under_hundred(suffix)
        return None if remainder is None else hundreds * 100 + remainder
    return _parse_under_hundred(tokens)


def _parse_under_hundred(tokens: list[str]) -> int | None:
    if len(tokens) == 1:
        token = tokens[0]
        if token in {"mười", "mươi"}:
            return 10
        return _parse_digit(token)
    if len(tokens) == 2:
        first, second = tokens
        first_digit = _parse_digit(first)
        second_digit = _parse_digit(second)
        if first == "mười" and second_digit is not None:
            return 10 + second_digit
        if second == "mươi" and first_digit is not None:
            return first_digit * 10
        return None
    if len(tokens) == 3 and tokens[1] == "mươi":
        first_digit = _parse_digit(tokens[0])
        last_digit = _parse_digit(tokens[2])
        return None if first_digit is None or last_digit is None else first_digit * 10 + last_digit
    if len(tokens) == 3 and tokens[0] == "mười":
        last_digit = _parse_digit(tokens[-1])
        return None if last_digit is None else 10 + last_digit
    return None


def _parse_digit(token: str) -> int | None:
    if token in _DIGITS:
        return _DIGITS[token]
    if token.isdigit() and len(token) == 1:
        return int(token)
    return None


def _normalize_number(match: re.Match[str]) -> tuple[str | None, str, str | None]:
    original = match.group()
    if not re.search(r"[^\W\d_]", original, re.UNICODE):
        return None, "number_itn", None
    tokens = original.lower().split()
    if tokens == ["không"]:
        return None, "number_itn", None
    if "triệu" in tokens and tokens[-1] != "triệu" and not any(
        token in {"nghìn", "ngàn"} for token in tokens
    ):
        return None, "number_itn", "ambiguous_million_remainder"
    value = parse_vietnamese_integer(original)
    if value is None:
        return None, "number_itn", None
    return str(value), "number_itn", None


def _format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")
