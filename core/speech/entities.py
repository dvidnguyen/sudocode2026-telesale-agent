"""Entities in written text (digits, codes, product names): the same keys as BTC asr/ground_truth.json.

Used for both sides of ASR scoring: ground truth (source text) and hypotheses (ITN of ASR output).
"""

from __future__ import annotations

import re
from datetime import date

from core.speech.tn import normalize

_SINGLE_DATE = re.compile(r"\d{1,2}/\d{1,2}(?:/\d{4})?")


def _iso_date(value: str, call_date: str) -> str | None:
    parts = [int(x) for x in value.split("/")]
    year = parts[2] if len(parts) == 3 else int(call_date[:4])
    try:
        return date(year, parts[1], parts[0]).isoformat()
    except ValueError:
        return None


def extract_entities(text: str, call_date: str, skus: dict[str, str]) -> dict:
    """{key: value or [values in text order]} for price_vnd, phone, order_id, room_area_m2, date, time,
    payment, sku. skus maps lexicon terms to SKU ids (only names that point to one product)."""
    found: dict[str, list] = {}

    def add(key: str, value) -> None:
        if value is not None and value not in found.setdefault(key, []):
            found[key].append(value)

    for s in normalize(text, "bac").spans:
        if s.kind == "money":
            add("price_vnd", s.value)
        elif s.kind == "phone":
            add("phone", s.value.replace("+84", "0"))
        elif s.kind == "order_id":
            add("order_id", s.value)
        elif s.kind == "area_m2":
            add("room_area_m2", s.value)
        elif s.kind == "date" and _SINGLE_DATE.fullmatch(str(s.value)):  # ranges are skipped
            add("date", _iso_date(s.value, call_date))
        elif s.kind == "time" and s.value:
            add("time", s.value)
        elif s.kind == "lexicon":
            if s.source == "COD":  # COD-0 is a promo code, not the payment method
                add("payment", "COD")
            if s.source in skus:
                add("sku", skus[s.source])
    return {k: (v[0] if len(v) == 1 else v) for k, v in found.items() if v}
