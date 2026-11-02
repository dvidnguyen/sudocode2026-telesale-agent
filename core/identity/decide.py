"""Fuzzy identity decisions behind one interface: typed answer + probabilities.

v0 is rule-based (probabilities are 0/1). A model-backed decider (e.g. Jev) can replace a function
here after shadow-mode evaluation, without changing the callers.
"""

from __future__ import annotations

from dataclasses import dataclass

from core.identity.extract import fold

# Phrases that mark a phone number as someone else's (delivery recipient, relative).
OTHER_PHONE_CUES = (
    "giao cho", "giao toi", "giao ve", "nguoi nhan", "nhan hang", "nhan giup",
    "cua chong", "cua vo", "cua me", "cua bo", "cua ba", "cua con", "cua ban",
    "so chong", "so vo", "so me", "so bo", "anh ay", "chi ay",
)


@dataclass
class Decision:
    answer: str
    probabilities: dict[str, float]


def phone_role(text: str) -> Decision:
    """Whose phone is mentioned in `text`: the caller's own ("caller") or someone else's ("other")."""
    t = fold(text)
    answer = "other" if any(cue in t for cue in OTHER_PHONE_CUES) else "caller"
    return Decision(answer, {answer: 1.0})
