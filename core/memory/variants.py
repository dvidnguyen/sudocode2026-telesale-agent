"""Product variants from BTC's static catalog (`catalog/products.json`): which variant a size / colour pair means.

Used by `consolidate` (a customer who changed size or colour after a variant was quoted gets the matching
variant SKU, superseding the old one) and by the brief (the product shown is the latest variant the customer
chose). Read-only and stateless: the catalog file does not change during a run, unlike stock or orders.
"""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache

from core.btc_tools import btc_dir


def fold(text: str | None) -> str:
    """Lower-case, no diacritics ("Đen" → "den"), as the catalog writes colours."""
    text = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower().strip()


@lru_cache(maxsize=1)
def _variants() -> dict[str, dict]:
    """variant_sku → {"parent", "size", "color"} for every product with variants."""
    raw = json.loads((btc_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))
    products = raw["products"] if isinstance(raw, dict) else raw
    return {v["variant_sku"]: {"parent": p["sku"], "size": v.get("size"), "color": v.get("color")}
            for p in products for v in p.get("variants") or []}


def variant_of(sku: str | None) -> dict | None:
    """{"parent", "size", "color"} of a variant SKU, or None (not a variant)."""
    return _variants().get(sku or "")


def matches(sku: str, size: str | None, color: str | None) -> bool:
    """True when the variant has this size and colour (a missing one is not checked)."""
    v = variant_of(sku)
    if v is None:
        return True
    return (not size or fold(v["size"]) == fold(size)) and (not color or fold(v["color"]) == fold(color))


def resolve(sku: str, size: str | None, color: str | None) -> str | None:
    """The variant of `sku`'s product with this size and colour (missing ones kept from `sku`), or None."""
    v = variant_of(sku)
    if v is None:
        return None
    want_size, want_color = fold(size or v["size"]), fold(color or v["color"])
    return next((s for s, w in _variants().items()
                 if w["parent"] == v["parent"] and fold(w["size"]) == want_size and fold(w["color"]) == want_color), None)
