"""Dialogue rules shared by the conversation loop (block while generating), `quality_report` (gate on written
sessions) and `eval/testsets/build_from_dev.py` (labels). Standard library only.

- Outcome of a call the customer ends without a tool outcome, on the 4 values of `schemas/scenario_format.md`
  (`expected_outcome`): the customer says they will come back → `hen_goi_lai` (BTC's own labels: SAMPLE-01 and
  SAMPLE-05 call_1, Phụ lục B call_1); the customer leaves without buying → `tu_choi` (the label's meaning).
- Loop: the same speaker says again, almost word for word, what they said earlier in the call.
"""

from __future__ import annotations

import difflib
import re
import unicodedata

# Sentence similarity at or above which a sentence counts as said again (calibrated on data/dev 2026-11-15:
# re-naming a product with its price scores ~0.76, a repeated "em chưa có thông tin …" 0.9–1.0).
REPEAT_SIMILARITY = 0.8
# Repeated turns per call that make a loop: the agent may restate once; a complaining persona may repeat its
# complaint once more than other customers.
AGENT_REPEATS_MAX = 1
CUSTOMER_REPEATS_MAX = 1
COMPLAINING_PERSONAS = {"khach_da_kenh_mau_thuan", "khach_goi_lan_3_het_kien_nhan"}
MIN_SENTENCE_WORDS = 4

# Customer says they will contact the shop again / wants to be contacted (text without diacritics).
COME_BACK_RX = re.compile(
    r"\b(goi|nhan|lien he|lien lac|bao|quay|ghe|hoi) (lai|sau)\b|\bhen (lai|em|shop)\b|"
    r"\b(nhan|goi|bao) (cho )?(em|shop|ben em) (sau|nhe|nha|nhé)\b|\bmai (chi|anh|em|minh|toi|co)\b.*\b(goi|nhan)\b|"
    r"\b(goi|nhan|lien he) (qua |cho )?(hotline|tong dai)\b",  # "chị gọi hotline luôn" (chat → hotline, J078)
)
# A negated contact ("không cần gọi lại", "đừng gọi lại", "khỏi nhắn") is a refusal, not a come-back (J080 S183).
NEGATED_CONTACT_RX = re.compile(r"\b(khong can|khong muon|khoi|dung|thoi khong|khong) (goi|nhan|lien he|lien lac)( lai)?\b")


def plain(text: str) -> str:
    """Lowercase, no diacritics, đ → d."""
    t = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").replace("đ", "d")


def will_come_back(customer_text: str) -> bool:
    """The customer says they will come back / be contacted again."""
    return bool(COME_BACK_RX.search(NEGATED_CONTACT_RX.sub(" ", plain(customer_text))))


def leave_outcome(customer_text: str) -> str:
    """BTC outcome of a call the customer ends without a tool outcome (order / callback / handoff)."""
    return "hen_goi_lai" if will_come_back(customer_text) else "tu_choi"


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", unicodedata.normalize("NFC", (text or "").lower())).split()


def sentences(text: str) -> list[str]:
    """Sentences long enough to judge a repeat; a short turn counts as one sentence."""
    parts = [s for s in re.split(r"(?<=[.?!])\s+", text or "") if len(_words(s)) >= MIN_SENTENCE_WORDS + 1]
    return parts or ([text] if len(_words(text)) >= MIN_SENTENCE_WORDS else [])


def similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _words(a), _words(b)).ratio()


def is_repeat(text: str, earlier: list[str]) -> bool:
    """Most sentences of `text` were already said (≥ REPEAT_SIMILARITY) in `earlier` turns of the same speaker."""
    said = [s for t in earlier for s in sentences(t)]
    mine = sentences(text)
    if not mine or not said:
        return False
    hits = sum(any(similarity(s, p) >= REPEAT_SIMILARITY for p in said) for s in mine)
    return hits * 2 >= len(mine)


def repeated_turns(turns, speaker: str) -> list[int]:
    """Indexes of `speaker`'s turns that repeat an earlier turn of the same speaker (turns: dicts or objects)."""
    out, earlier = [], []
    for i, turn in enumerate(turns):
        who = turn["speaker"] if isinstance(turn, dict) else turn.speaker
        text = (turn["text"] if isinstance(turn, dict) else turn.text) or ""
        if who != speaker:
            continue
        if is_repeat(text, earlier):
            out.append(i)
        earlier.append(text)
    return out


def loop_reason(turns, persona_id: str | None) -> str | None:
    """Why the call loops (None if it does not): too many turns saying again what was already said."""
    agent = repeated_turns(turns, "A")
    customer = repeated_turns(turns, "C")
    customer_max = CUSTOMER_REPEATS_MAX + (1 if persona_id in COMPLAINING_PERSONAS else 0)
    reasons = []
    if len(agent) > AGENT_REPEATS_MAX:
        reasons.append(f"agent repeats at turns {agent}")
    if len(customer) > customer_max:
        reasons.append(f"customer repeats at turns {customer}")
    return "; ".join(reasons) or None


# After a booked callback the agent talks as if that later call were happening now (S095, S113).
CALLBACK_NOW_RX = re.compile(r"gọi lại (đúng hẹn |cho \w+ )?(đây|rồi đây)|em nối tiếp|em gọi lại đúng hẹn", re.I)


def budget_dead_end(calls: list[dict]) -> str | None:
    """A catalog.search capped by max_price_vnd found nothing and the agent never looked without the cap (S023, S026)."""
    def scope(args: dict) -> tuple:
        return args.get("category") or "", args.get("query") or ""
    uncapped = {scope(c["args"]) for c in calls if c["name"] == "catalog.search" and "max_price_vnd" not in c["args"]}
    uncapped_categories = {cat for cat, _ in uncapped if cat}
    for c in calls:
        args, result = c["args"], c.get("result") or {}
        if c["name"] != "catalog.search" or "max_price_vnd" not in args or result.get("total") != 0:
            continue
        cat = args.get("category") or ""
        if scope(args) not in uncapped and not (cat and any(u.startswith(cat) or cat.startswith(u)
                                                            for u in uncapped_categories)):
            return f"catalog.search {args} found nothing and was never retried without max_price_vnd"
    return None


def callback_now(turns) -> str | None:
    """Agent text after a booked schedule.callback that acts out the later call now, or None."""
    booked = False
    for turn in turns:
        who = turn["speaker"] if isinstance(turn, dict) else turn.speaker
        calls = (turn.get("tool_calls") if isinstance(turn, dict) else getattr(turn, "tool_calls", None)) or []
        text = (turn["text"] if isinstance(turn, dict) else turn.text) or ""
        if who != "A":
            continue
        if booked and CALLBACK_NOW_RX.search(text):
            return f"after the callback was booked: {text[:80]!r}"
        booked = booked or any(c.get("name") == "schedule.callback" and (c.get("result") or {}).get("callback_id")
                               for c in calls)
    return None


# A clock time written as on a screen ("10:00", "14:30"); people say "10 giờ sáng", "2 rưỡi chiều" (user, 2026-11-15).
CLOCK_RX = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b(\s*(?:sáng|trưa|chiều|tối|đêm)\b)?")


def _day_part(hour: int) -> str:
    return "sáng" if hour < 11 else "trưa" if hour < 13 else "chiều" if hour < 18 else "tối"


def spoken_clock(hour: int, minute: int, with_part: bool = True) -> str:
    """'10 giờ sáng', '2 rưỡi chiều', '10 giờ kém 15 sáng', '2 giờ 20 chiều' for hour:minute (24 h)."""
    if minute >= 45:
        hour = (hour + 1) % 24
    h12 = hour if hour <= 12 else hour - 12
    if minute == 0:
        said = f"{h12} giờ"
    elif minute == 30:
        said = f"{h12} rưỡi"
    elif minute >= 45:
        said = f"{h12} giờ kém {60 - minute}"
    else:
        said = f"{h12} giờ {minute}"
    return f"{said} {_day_part(hour)}" if with_part else said


def say_clock_times(text: str) -> str:
    """`text` with every HH:MM said the Vietnamese way; a day part already written after it is kept, not doubled."""
    def repl(m: re.Match) -> str:
        said = spoken_clock(int(m.group(1)), int(m.group(2)), with_part=not m.group(3))
        return said + (m.group(3) or "")
    return CLOCK_RX.sub(repl, text or "")
