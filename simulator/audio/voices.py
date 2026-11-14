"""ZeroTTS voice per speaker. Region labels are the team's own listening, not vendor metadata."""

from __future__ import annotations

import zlib

AGENT_VOICE = {"voice": "anhquan", "dialect": "nam", "gender": "m"}

# (region, gender) -> voices; a customer keeps the same voice across all their sessions.
CUSTOMER_VOICES: dict[tuple[str, str], list[str]] = {
    ("bac", "f"): ["baotrang"],
    ("bac", "m"): ["giahuy", "tiendat"],
    ("nam", "f"): ["thanhvy", "ngocanh"],
    ("nam", "m"): ["quangminh"],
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
    """{voice, dialect, gender} for a customer. Raises for regions with no voice yet (trung)."""
    gender = gender_of(honorific)
    pool = CUSTOMER_VOICES.get((region, gender))
    if not pool:
        raise ValueError(f"no TTS voice for region={region} gender={gender}")
    return {"voice": pool[zlib.crc32(customer_id.encode()) % len(pool)], "dialect": region, "gender": gender}
