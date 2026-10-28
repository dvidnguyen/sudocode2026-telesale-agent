from __future__ import annotations

import re


def normalize(text: str) -> str:
    """Chuẩn hóa text và định dạng số cơ bản."""
    text = text.strip().lower()
    replacements = {"ko": "không", "kh": "không", "dc": "được", "mik": "mình"}
    for source, target in replacements.items():
        text = re.sub(rf"\b{source}\b", target, text)
    text = re.sub(r"(\d+(?:[.,]\d+)?)\s*(tr|triệu)\b", r"\1 triệu", text)
    text = re.sub(r"(?<!\d)(\+84|0)(?:[ .-]?\d){9}(?!\d)", "[PHONE]", text)
    return re.sub(r"\s+", " ", text)
