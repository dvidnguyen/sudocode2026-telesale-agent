from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any

from jsonschema import ValidationError, validate


RESPONSE_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "normalized_text": {"type": "string"},
        "changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "original": {"type": "string"},
                    "normalized": {"type": "string"},
                    "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                    "reason": {"type": "string"},
                },
                "required": ["original", "normalized", "confidence", "reason"],
                "additionalProperties": False,
            },
        },
        "needs_review": {"type": "boolean"},
    },
    "required": ["normalized_text", "changes", "needs_review"],
    "additionalProperties": False,
}

_PHONE_RE = re.compile(r"(?<!\w)(?:\+?84|0)(?:[\s().-]*\d){8,10}(?!\w)")
_DATE_TIME_RE = re.compile(
    r"(?<!\w)\d{1,2}(?:[/-]\d{1,2}){1,2}(?!\w)|(?<!\w)\d{1,2}:\d{2}(?!\w)"
)
_SIZE_RE = re.compile(
    r"\b(?:size|cỡ)\s*[:=]?\s*(?:(?:[xX]{1,4}[sSmMlLeE]|[sSmMlLeE]|[1-5]?[xX][lL]|[fF]ree(?:\s*size)?|[oO]nesize)|\d{1,3}(?:\.5)?)\b",
    re.IGNORECASE,
)
_NUMBER_OR_CODE_RE = re.compile(
    r"(?<!\w)(?:[a-z]{1,8}[-_]?)?\d+(?:[.,]\d+)*(?:[a-zđ²]+)?(?:[-_][a-z0-9]+)*(?!\w)",  # 4.890.000đ, 35m²
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ValidatedResponse:
    normalized_text: str
    changes: tuple[dict[str, object], ...]
    needs_review: bool


class InvalidProviderResponse(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def parse_structured_response(response_text: str, *, max_text_length: int) -> ValidatedResponse:
    if len(response_text) > max_text_length * 8 + 16_384:
        raise InvalidProviderResponse("normalization_response_too_large")

    try:
        payload = json.loads(response_text)
    except (json.JSONDecodeError, TypeError) as exc:
        raise InvalidProviderResponse("normalization_invalid_json") from exc

    try:
        validate(instance=payload, schema=RESPONSE_JSON_SCHEMA)
    except ValidationError as exc:
        raise InvalidProviderResponse("normalization_invalid_schema") from exc

    normalized_text = payload["normalized_text"]
    if not normalized_text.strip():
        raise InvalidProviderResponse("normalization_empty_output")
    if len(normalized_text) > max_text_length:
        raise InvalidProviderResponse("normalization_output_too_long")
    if len(payload["changes"]) > 128:
        raise InvalidProviderResponse("normalization_invalid_schema")

    for change in payload["changes"]:
        if any(
            len(change[field]) > 4096
            for field in ("original", "normalized", "reason")
        ):
            raise InvalidProviderResponse("normalization_invalid_schema")
        confidence = change["confidence"]
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise InvalidProviderResponse("normalization_invalid_schema")

    return ValidatedResponse(
        normalized_text=normalized_text,
        changes=tuple(payload["changes"]),
        needs_review=payload["needs_review"],
    )


def find_critical_literals(text: str) -> tuple[str, ...]:
    matches: list[tuple[int, int, str]] = []
    for pattern in (_PHONE_RE, _DATE_TIME_RE, _SIZE_RE, _NUMBER_OR_CODE_RE):
        matches.extend((match.start(), match.end(), match.group()) for match in pattern.finditer(text))

    if not matches:
        return ()

    matches.sort(key=lambda item: (item[0], -item[1]))
    merged: list[tuple[int, int]] = []
    for start, end, _ in matches:
        if merged and start < merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(text[start:end] for start, end in merged)


def validate_critical_literals(raw_text: str, normalized_text: str) -> bool:
    original = Counter(span.casefold() for span in find_critical_literals(raw_text))
    normalized = Counter(
        span.casefold() for span in find_critical_literals(normalized_text)
    )
    return original == normalized


def validate_preservation_of_raw_literals(raw_text: str, normalized_text: str) -> bool:
    """Ensure any critical codes, phone numbers, or numbers in raw_text are preserved."""
    raw_literals = find_critical_literals(raw_text)
    if not raw_literals:
        return True
    norm_lower = normalized_text.casefold()
    norm_nospace = norm_lower.replace(" ", "")
    for lit in raw_literals:
        lit_lower = lit.casefold()
        lit_clean = lit_lower.replace(" ", "")
        if lit_lower in norm_lower or lit_clean in norm_nospace:
            continue
        # Check if it was an ITN currency abbreviation like '249k' transformed to '249.000'
        if lit_clean.endswith("k") and lit_clean[:-1].isdigit():
            num_part = lit_clean[:-1]
            if f"{num_part}.000" in norm_lower or f"{num_part}000" in norm_nospace:
                continue
        return False
    return True

