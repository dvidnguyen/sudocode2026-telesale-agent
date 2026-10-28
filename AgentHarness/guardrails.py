from __future__ import annotations
import re

def mask_input(text: str) -> str:
    """Che số điện thoại và email trong input."""
    text = re.sub(r"(?<!\d)(?:\+84|0)(?:[ .-]?\d){9}(?!\d)", "[PHONE]", text)
    return re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[EMAIL]", text)


def check_output(text: str) -> dict:
    """Kiểm tra PII trong câu trả lời."""
    has_phone = bool(re.search(r"(?<!\d)0\d{9}(?!\d)", text))
    has_email = bool(re.search(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", text))
    return {
        "status": "fail" if has_phone or has_email else "pass",
        "reasons": [
            reason
            for present, reason in (
                (has_phone, "phone_in_answer"),
                (has_email, "email_in_answer"),
            )
            if present
        ],
    }
