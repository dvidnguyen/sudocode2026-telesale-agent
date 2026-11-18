"""ASR Evaluation Standards module for Telesale Agent Benchmark.

Implements rigorous Word Error Rate (WER), Character Error Rate (CER),
Text Normalization (TN), and Entity Accuracy evaluations according to
standardized speech recognition benchmarking protocols.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

import jiwer

from core.speech import normalize

# Dialect canonicalization regexes
_DIALECT_NGAN = re.compile(r"(?<!\w)ngàn(?!\w)", re.IGNORECASE)
_DIALECT_TRAM_LE = re.compile(r"(?<!\w)trăm lẻ(?!\w)", re.IGNORECASE)
_WHITESPACE = re.compile(r"\s+")
_PUNCTUATION = re.compile(r"[^\w\s]")
_PHONE_NON_DIGITS = re.compile(r"[\s\.\-\(\)]")
_PHONE_PATTERN = re.compile(r"^0\d{9}$")


def normalize_raw(text: str) -> str:
    """Minimal text normalization for Raw WER / Raw CER.
    1. Unicode NFC normalization.
    2. Lowercase.
    3. Whitespace strip & collapse.
    Preserves all numbers, punctuation, and Vietnamese diacritics.
    """
    if not text:
        return ""
    t = unicodedata.normalize("NFC", str(text).lower())
    return _WHITESPACE.sub(" ", t).strip()


def canon_dialect(text: str) -> str:
    """Canonicalize Vietnamese regional dialects (South to North).
    - 'ngàn' -> 'nghìn'
    - 'trăm lẻ' -> 'trăm linh'
    """
    if not text:
        return ""
    t = _DIALECT_NGAN.sub("nghìn", text)
    return _DIALECT_TRAM_LE.sub("trăm linh", t)


def normalize_full(text: str) -> str:
    """Full standardized text normalization for Normalized WER / Normalized CER.
    1. Text Normalization (TN) via core.speech.normalize(text, 'bac') to verbalize numbers/currencies/units.
    2. Regional dialect canonicalization (ngàn -> nghìn, trăm lẻ -> trăm linh).
    3. Unicode NFC normalization.
    4. Lowercase conversion.
    5. Punctuation removal (replaced with space to avoid word sticking).
    6. Whitespace strip & collapse.
    Strictly preserves Vietnamese diacritics and does NOT perform arbitrary spell checking.
    """
    if not text:
        return ""
    # 1. Spoken Vietnamese text normalization
    tn_text = normalize(text, "bac").text
    # 2. Dialect canonicalization
    cd_text = canon_dialect(tn_text)
    # 3. Unicode NFC and lowercase
    t = unicodedata.normalize("NFC", cd_text.lower())
    # 4. Remove punctuation
    t = _PUNCTUATION.sub(" ", t)
    # 5. Collapse spaces
    return _WHITESPACE.sub(" ", t).strip()


def calculate_wer_details(ref: str, hyp: str) -> dict[str, Any]:
    """Calculate Word Error Rate (WER) with exact breakdown of S, D, I, H, N.
    WER = (S + D + I) / N * 100%
    """
    ref_clean = ref.strip()
    hyp_clean = hyp.strip()

    if not ref_clean and not hyp_clean:
        return {
            "substitutions": 0,
            "deletions": 0,
            "insertions": 0,
            "hits": 0,
            "total_words": 0,
            "wer": 0.0,
        }
    if not ref_clean:
        hyp_words = hyp_clean.split()
        return {
            "substitutions": 0,
            "deletions": 0,
            "insertions": len(hyp_words),
            "hits": 0,
            "total_words": 0,
            "wer": 100.0,
        }
    if not hyp_clean:
        ref_words = ref_clean.split()
        n = len(ref_words)
        return {
            "substitutions": 0,
            "deletions": n,
            "insertions": 0,
            "hits": 0,
            "total_words": n,
            "wer": 100.0,
        }

    out = jiwer.process_words(ref_clean, hyp_clean)
    n = out.substitutions + out.deletions + out.hits
    wer = round(100.0 * (out.substitutions + out.deletions + out.insertions) / n, 2) if n > 0 else 0.0

    return {
        "substitutions": int(out.substitutions),
        "deletions": int(out.deletions),
        "insertions": int(out.insertions),
        "hits": int(out.hits),
        "total_words": int(n),
        "wer": wer,
    }


def calculate_cer_details(ref: str, hyp: str, remove_spaces: bool = True) -> dict[str, Any]:
    """Calculate Character Error Rate (CER) with exact breakdown of S, D, I, H, N.
    CER = (S + D + I) / N * 100%
    By standard convention in speech evaluation, spaces are omitted from CER to prevent
    whitespace tokenization differences from skewing character accuracy.
    """
    ref_c = ref.replace(" ", "") if remove_spaces else ref
    hyp_c = hyp.replace(" ", "") if remove_spaces else hyp

    if not ref_c and not hyp_c:
        return {
            "substitutions": 0,
            "deletions": 0,
            "insertions": 0,
            "hits": 0,
            "total_chars": 0,
            "cer": 0.0,
        }
    if not ref_c:
        return {
            "substitutions": 0,
            "deletions": 0,
            "insertions": len(hyp_c),
            "hits": 0,
            "total_chars": 0,
            "cer": 100.0,
        }
    if not hyp_c:
        n = len(ref_c)
        return {
            "substitutions": 0,
            "deletions": n,
            "insertions": 0,
            "hits": 0,
            "total_chars": n,
            "cer": 100.0,
        }

    out = jiwer.process_characters(ref_c, hyp_c)
    n = out.substitutions + out.deletions + out.hits
    cer = round(100.0 * (out.substitutions + out.deletions + out.insertions) / n, 2) if n > 0 else 0.0

    return {
        "substitutions": int(out.substitutions),
        "deletions": int(out.deletions),
        "insertions": int(out.insertions),
        "hits": int(out.hits),
        "total_chars": int(n),
        "cer": cer,
    }


def normalize_phone_number(val: Any) -> str | None:
    """Normalize phone number to 10-digit format starting with 0.
    1. Strip spaces, dots, dashes, parentheses.
    2. Convert international prefix '+84' to '0'.
    3. Require strict 10 digits matching regex ^0\\d{9}$.
    Rejects incomplete, missing, or guessed digits.
    """
    if val is None:
        return None
    s = _PHONE_NON_DIGITS.sub("", str(val).strip())
    if s.startswith("+84"):
        s = "0" + s[3:]
    elif s.startswith("84") and len(s) == 11:
        s = "0" + s[2:]
    if _PHONE_PATTERN.fullmatch(s):
        return s
    return None


def normalize_money_amount(val: Any) -> int | None:
    """Normalize monetary value to integer VND amount.
    Supports integers, floats, and strings with thousand separators (dots, commas),
    currency symbols ('đ', 'VND'), or suffix notation ('k' -> 1000).
    Rejects malformed values.
    """
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return int(val)
    s = str(val).strip().lower()
    s = s.replace("vnd", "").replace("đ", "").replace("đồng", "").strip()
    # Check suffix k
    factor = 1
    if s.endswith("k"):
        factor = 1000
        s = s[:-1].strip()
    elif s.endswith("triệu"):
        factor = 1000000
        s = s[:-5].strip()
    elif s.endswith("nghìn") or s.endswith("ngàn"):
        factor = 1000
        s = s[:-5].strip()

    # Remove dots and commas
    s = s.replace(".", "").replace(",", "").replace(" ", "")
    try:
        val_float = float(s)
        return int(val_float * factor)
    except (ValueError, TypeError):
        return None


def normalize_entity_value(entity_type: str, val: Any) -> Any:
    """Normalize entity value based on entity type for exact comparison."""
    if val is None:
        return None
    if entity_type == "phone":
        return normalize_phone_number(val)
    if entity_type == "price_vnd":
        return normalize_money_amount(val)
    if entity_type == "order_id":
        return str(val).strip().upper()
    if entity_type == "payment":
        return str(val).strip().upper()
    if entity_type == "room_area_m2":
        s = str(val).strip().replace("m2", "").replace("mét vuông", "").strip()
        try:
            return str(int(float(s)))
        except (ValueError, TypeError):
            return s
    return str(val).strip()


def evaluate_entity_slot(
    entity_type: str,
    expected_values: list[Any] | Any,
    actual_values: list[Any] | Any,
) -> dict[str, Any]:
    """Evaluate entity recognition for a single dialogue slot.
    Fixes the bug where list representations like "['OD600001', 'OD600002']" were stringified
    and compared against expected elements.

    Returns:
    {
        "expected": list of normalized expected items,
        "actual": list of normalized actual items,
        "slot_match": bool (true if actual extracted items satisfy the slot requirement),
        "instance_matches": int,
        "instance_total": int,
        "unmatched_expected": list of expected items not found
    }
    """
    exp_raw = expected_values if isinstance(expected_values, list) else ([expected_values] if expected_values is not None else [])
    act_raw = actual_values if isinstance(actual_values, list) else ([actual_values] if actual_values is not None else [])

    norm_exp = [normalize_entity_value(entity_type, x) for x in exp_raw]
    norm_exp = [x for x in norm_exp if x is not None]

    norm_act = [normalize_entity_value(entity_type, x) for x in act_raw]
    norm_act = [x for x in norm_act if x is not None]

    # Slot level match: at least one of actual values matches expected values (BTC guideline)
    slot_match = any(act in norm_exp for act in norm_act) if norm_exp and norm_act else (not norm_exp and not norm_act)

    # Instance level matching (greedy 1-to-1 multiset matching)
    rem_act = list(norm_act)
    matched_count = 0
    unmatched_expected = []
    for exp_item in norm_exp:
        if exp_item in rem_act:
            matched_count += 1
            rem_act.remove(exp_item)
        else:
            unmatched_expected.append(exp_item)

    return {
        "expected": norm_exp,
        "actual": norm_act,
        "slot_match": slot_match,
        "instance_matches": matched_count,
        "instance_total": len(norm_exp),
        "unmatched_expected": unmatched_expected,
    }
