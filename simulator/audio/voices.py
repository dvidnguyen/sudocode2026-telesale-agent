"""VieNeu-TTS v3 Turbo preset voice per speaker, chosen by the team after listening (2026-11-15)."""

from __future__ import annotations

import zlib

AGENT_VOICE = {"voice": "Xuân Vĩnh", "dialect": "bac", "gender": "m"}

# (region, gender) -> voices; a customer keeps the same voice across all their sessions.
CUSTOMER_VOICES: dict[tuple[str, str], list[str]] = {
    ("bac", "f"): ["Đoan Trang"],
    ("bac", "m"): ["Thanh Bình"],
    ("nam", "f"): ["Mỹ Duyên"],
    ("nam", "m"): ["Adam"],
    ("trung", "f"): ["Ngọc Trân"],
    ("trung", "m"): ["Quang Sơn"],
}

_FEMALE = {"chị", "cô", "bà", "em gái"}
_MALE = {"anh", "chú", "ông", "bác"}


def gender_of(honorific: str) -> str:
    """'f' or 'm' from how the agent addresses the customer."""
    h = honorific.strip().lower()
    if h in _FEMALE:
        return "f"
    if h in _MALE:
        return "m"
    raise ValueError(f"unknown honorific {honorific!r}")


def customer_voice(customer_id: str, region: str, honorific: str) -> dict:
    """{voice, dialect, gender} for a customer. Raises for a (region, gender) with no voice yet."""
    gender = gender_of(honorific)
    pool = CUSTOMER_VOICES.get((region, gender))
    if not pool:
        raise ValueError(f"no TTS voice for region={region} gender={gender}")
    return {"voice": pool[zlib.crc32(customer_id.encode()) % len(pool)], "dialect": region, "gender": gender}
