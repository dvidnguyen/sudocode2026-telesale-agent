"""Product variants and names from BTC's static catalog (`catalog/products.json`): which variant a size / colour pair
means, and which products a customer named.

Used by `consolidate` (a customer who changed size or colour after a variant was quoted gets the matching
variant SKU, superseding the old one) and by the brief (the product shown is the latest variant the customer
chose). Read-only and stateless: the catalog file does not change during a run, unlike stock or orders.
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache

from core.btc.mock_tools import btc_dir


def fold(text: str | int | None) -> str:
    """Lower-case, no diacritics ("Đen" → "den"), as the catalog writes colours; sizes may be ints (38)."""
    text = unicodedata.normalize("NFD", ("" if text is None else str(text)).replace("đ", "d").replace("Đ", "D"))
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


def variants_of(sku: str | None) -> list[str]:
    """Variant SKUs of a parent product ([] for a variant or a product without variants)."""
    return [v for v, info in _variants().items() if info["parent"] == sku]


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


# Words every product of a category shares: a name matches on the rest ("AirPure Mini" → airpure, mini).
GENERIC_WORDS = {"may", "loc", "khong", "khi", "nuoc", "quat", "dung", "thap", "noi", "chien", "dau", "giay", "chay",
                 "bo", "tat", "the", "thao", "ao", "khoac", "gio", "xe", "day", "ghe", "o", "to", "binh", "sua", "tui",
                 "tru", "hut", "dien", "doi", "loi", "thay", "the", "mang", "cho", "be", "va", "voi", "ro", "uf", "lit",
                 "dc", "inverter", "sneaker", "trekking", "tiet", "trung", "say", "kho", "ham", "ban", "ngung", "gap", "gon", "chieu"}
ACCESSORY_WORDS = {"mang", "loi", "phu", "kien"}  # an accessory matches only when the customer names one


@lru_cache(maxsize=1)
def _name_tokens() -> dict[str, tuple[frozenset[str], frozenset[str], bool]]:
    """product sku → (distinctive name tokens, model-code tokens, is accessory)."""
    raw = json.loads((btc_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))
    products = raw["products"] if isinstance(raw, dict) else raw
    out = {}
    for p in products:
        words = re.findall(r"[a-z0-9]+", fold(p.get("name").split("—")[0]))
        toks = frozenset(t for t in words if t not in GENERIC_WORDS)
        # "F-409", "TS16": a code with a digit names the model even without the brand
        code = frozenset(t for t in toks if any(c.isdigit() for c in t))
        if not any(len(t) >= 3 for t in code):
            code = frozenset()  # "2" alone ("RunLite 2") is not a model code
        elif code:
            code = code | {t for t in toks if len(t) == 1}
        if toks:
            out[p["sku"]] = (toks, code, "phu-kien" in (p.get("category") or ""))
    return out


def named_products(text: str) -> list[str]:
    """Product SKUs the text names (all distinctive name tokens, or the model code like "F-409"), most specific
    first; a match whose tokens are a subset of another is dropped, accessories only when the text names one."""
    words = set(re.findall(r"[a-z0-9]+", fold(text)))
    wants_accessory = bool(words & ACCESSORY_WORDS)
    names = _name_tokens()
    letters = {sku: frozenset(t for t in toks if not t.isdigit()) for sku, (toks, _c, _a) in names.items()}
    unique = {sku for sku, a in letters.items() if a and sum(1 for b in letters.values() if b == a) == 1}
    hits = {sku: toks for sku, (toks, code, acc) in names.items()
            if (toks <= words or (code and code <= words) or (sku in unique and letters[sku] <= words))
            and (wants_accessory or not acc)}
    keep = [sku for sku, toks in hits.items() if not any(toks < other for other in hits.values())]
    return sorted(keep, key=lambda s: -len(hits[s]))


@lru_cache(maxsize=1)
def _names() -> dict[str, str]:
    raw = json.loads((btc_dir() / "catalog" / "products.json").read_text(encoding="utf-8"))
    products = raw["products"] if isinstance(raw, dict) else raw
    return {p["sku"]: p.get("name") or "" for p in products}


def product_name(sku: str | None) -> str:
    """Catalog name of a product SKU or of a variant's parent ("SKU-SN-RUN2-42-DEN" → "Giày chạy bộ RunLite 2 Pro")."""
    v = variant_of(sku)
    return _names().get(v["parent"] if v else (sku or ""), "")


def is_accessory(sku: str | None) -> bool:
    """True for a spare part / accessory (catalog category `*/phu-kien`), e.g. a replacement filter."""
    return bool(sku) and _name_tokens().get(sku, (None, None, False))[2]
