"""Text normalisation of a customer turn before the LLM and the extractor (C.1 mục D, text part).

Rules only, conservative: the goal is that numbers, units and chat shorthand reach the model and the regexes
(`amounts()`, area, budget) in one canonical form. What is not certain is left alone — the LLM reads
Vietnamese chat well; a wrong rewrite is worse than none.

- Teencode / chat shorthand: standalone tokens only (`ko` → `không`, `bn` → `bao nhiêu`, `đc` → `được`...).
  Single letters that collide with product codes or sizes (`a`, `e`, `s`, `m`, `x`) are never touched.
- Amounts, phones, order ids, dates, times, areas said in words: core.speech ITN writes them out
  (`bốn triệu tám trăm chín mươi nghìn` → `4.890.000đ`, `ô đê sáu trăm ngàn không trăm lẻ một` → `OD600001`).
  Other number words: `hai mươi` → `20`. `năm` is a number only next to other number words or a unit
  (`năm triệu`), never alone (`năm nay`, `năm sau`).
- Units: `mét vuông` / `m vuông` / `m²` → `m2`; `20 m2` → `20m2`.
- Idempotent: `normalize_text(normalize_text(x)) == normalize_text(x)`. PII tokens (`[PHONE_1]`,
  `[ADDRESS_1]`) and the closing cue are left as they are.

# One function for both channels (chat text and ASR transcripts), in this order:
# teencode (rules here) -> core.normalization (core.speech ITN for money / phone / order id / date / time /
# area / COD / product names, rule-based domain correction, literal checks)
# -> remaining number words -> units (`m²` -> `m2`). Callers run it BEFORE PII redaction, so a phone said in
# words ("không chín một bảy...") becomes digits and gets masked.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from functools import lru_cache


def fold(text: str) -> str:
    """Lower-case, no diacritics: rule patterns written in ASCII match unaccented chat ("con hang ko") too."""
    text = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()

log = logging.getLogger(__name__)

# ----------------------------------------------------------------------------- teencode
TEENCODE: dict[str, str] = {
    "ko": "không", "hok": "không", "hong": "không", "kh": "không", "khg": "không", "khong": "không",
    "k": "không",  # guarded: not next to a digit ("5k", "k tiền")
    "bn": "bao nhiêu", "bnh": "bao nhiêu", "bnhiu": "bao nhiêu",
    "đc": "được", "dc": "được", "đk": "được", "dk": "được",
    "ntn": "như thế nào", "ngta": "người ta", "ng": "người",
    "j": "gì", "ms": "mới", "mik": "mình", "mk": "mình", "mún": "muốn", "nhìu": "nhiều", "nhiu": "nhiêu",
    "bik": "biết", "bít": "biết", "đg": "đang", "dg": "đang", "trc": "trước", "chx": "chưa", "cx": "cũng",
    "hum": "hôm", "hqua": "hôm qua", "vs": "với", "nt": "nhắn tin", "ib": "nhắn", "sdt": "số điện thoại",
    "sđt": "số điện thoại", "đt": "điện thoại", "nv": "nhân viên", "r": "rồi", "rùi": "rồi", "oke": "ok",
    "okie": "ok", "okê": "ok", "uk": "ừ", "uh": "ừ", "um": "ừ", "ừm": "ừ", "ak": "à", "ah": "à",
    "hnay": "hôm nay", "hn": "hôm nay", "wa": "quá", "wá": "quá", "lun": "luôn", "lém": "lắm",
    "thik": "thích", "thjk": "thích", "iu": "yêu", "zậy": "vậy", "z": "vậy", "zị": "vậy",
}
# `k` and `r` only when clearly a word, not a unit or a letter in a code: not next to a digit, "-" or ".".
_GUARDED = {"k", "r", "z", "ng"}
_TEEN_RX = re.compile(r"(?<![\w\-./])(" + "|".join(sorted(map(re.escape, TEENCODE), key=len, reverse=True)) + r")(?![\w\-./])",
                      re.IGNORECASE)


def _teencode(text: str) -> str:
    def sub(m: re.Match) -> str:
        tok = m.group(1)
        low = tok.lower()
        if len(tok) >= 2 and tok.isupper():
            return tok  # "DC inverter", "USB", "COD": a code, not chat shorthand
        if low in ("dc", "đc"):
            after_tail = text[m.end():m.end() + 15]
            if re.match(r"^\s+(?:inverter|invester|motor|động cơ)\b", after_tail, re.I):
                return "DC"
        if low in _GUARDED:
            before = text[max(0, m.start() - 2):m.start()]
            after = text[m.end():m.end() + 2]
            if re.search(r"\d\s?$", before) or re.match(r"^\s?\d", after):
                return tok
        out = TEENCODE[low]
        return out.capitalize() if tok[0].isupper() and out[0].islower() else out
    return _TEEN_RX.sub(sub, text)


# ----------------------------------------------------------------------------- numbers in words
_DIGITS = {"một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "sáu": 6,
           "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9}  # no "không": "không khí", "9 triệu không?" are not zeros
_TENS = {"mười": 10, "mươi": 10}
_HUNDRED = {"trăm": 100}
_BIG = {"nghìn": 1_000, "ngàn": 1_000, "triệu": 1_000_000, "tỷ": 1_000_000_000, "tỉ": 1_000_000_000}
_SKIP = {"linh", "lẻ"}
_WORDS = set(_DIGITS) | set(_TENS) | set(_HUNDRED) | set(_BIG) | _SKIP
_NUM_RX = re.compile(r"(?<![\w])((?:(?:" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")\s+)*(?:"
                     + "|".join(sorted(_WORDS, key=len, reverse=True)) + r"))(?![\w])", re.IGNORECASE)
# words that make a lone "năm" / "tư" a time or ordinal, not a number
_NOT_A_NUMBER_BEFORE = re.compile(r"(cuối|đầu|hàng|mỗi|sang|qua|nửa|thứ|buổi|lớp|tháng|ngày)\s*$", re.IGNORECASE)
_NOT_A_NUMBER_AFTER = re.compile(r"^\s*(nay|sau|ngoái|rồi|trước|tới|kia|học|mới|nhất|tư)\b", re.IGNORECASE)
# place names that start with a number word ("Ba Đình", "Hai Bà Trưng"), also when ASR writes them lowercase
_PLACE_AFTER = {
    "ba": re.compile(r"^\s+(đình|vì|tri|bể|chẽ|tơ|đồn|láng)(?![\w])", re.IGNORECASE),
    "hai": re.compile(r"^\s+bà\s+trưng(?![\w])", re.IGNORECASE),
    "bảy": re.compile(r"^\s+hiền(?![\w])", re.IGNORECASE),
    "năm": re.compile(r"^\s+căn(?![\w])", re.IGNORECASE),
}
_SENTENCE_START = re.compile(r"(^|[.!?:\n]\s*)$")
_CAPITALIZED_NEXT = re.compile(r"^\s+[A-ZÀ-ỸĐ]")


def _proper_name(phrase: str, before: str, after: str) -> bool:
    """One number word that is part of a name: a known place, or capitalized mid-sentence before a capitalized word."""
    word = phrase.lower()
    if word in _PLACE_AFTER and _PLACE_AFTER[word].match(after):
        return True
    return phrase[0].isupper() and not _SENTENCE_START.search(before) and bool(_CAPITALIZED_NEXT.match(after))


def _group_value(words: list[str]) -> int | None:
    """Value of number words below 1000 (`hai mươi lăm`, `một trăm linh năm`, `ba mươi`)."""
    value, current = 0, None
    for w in words:
        if w in _SKIP:
            continue
        if w in _HUNDRED:
            value += (current if current is not None else 1) * 100
            current = None
        elif w in _TENS:
            if w == "mười":
                value += 10
            else:
                if current is None:
                    return None
                value += current * 10
            current = None
        elif w in _DIGITS:
            if current is not None:
                if w in ("lăm", "mốt"):  # "hai lăm" = 25, "hai mốt" = 21 (spoken, "mươi" dropped)
                    value += current * 10 + _DIGITS[w]
                    current = None
                    continue
                return None
            current = _DIGITS[w]
        else:
            return None
    if current is not None:
        value += current
    return value


def _words_value(words: list[str]) -> list[tuple[int, str | None]] | None:
    """Split `[4 triệu] [890 nghìn]` → [(4, "triệu"), (890, "nghìn")]; None if not a number phrase."""
    out, group = [], []
    for w in words:
        if w in _BIG:
            v = _group_value(group) if group else 1
            if v is None:
                return None
            out.append((v, w))
            group = []
        else:
            group.append(w)
    if group:
        v = _group_value(group)
        if v is None:
            return None
        out.append((v, None))
    return out or None


def _numbers(text: str) -> str:
    def sub(m: re.Match) -> str:
        phrase = m.group(1)
        words = phrase.lower().split()
        if len(words) == 1 and words[0] in ("năm", "tư", "một", "linh", "lẻ", "mốt", "lăm"):
            return phrase  # "năm nay", "tư vấn", "một chút": too ambiguous alone
        if words[0] not in _DIGITS and words[0] != "mười":
            return phrase  # "9 triệu", "triệu" / "mươi" alone: the unit belongs to the digits before it
        before = text[:m.start()]
        after = text[m.end():]
        if len(words) == 1 and _proper_name(phrase, before, after):
            return phrase
        if words[0] in ("năm", "tư") and (_NOT_A_NUMBER_BEFORE.search(before) or (len(words) == 1)):
            return phrase
        if words[-1] in ("năm", "tư") and _NOT_A_NUMBER_AFTER.match(after):
            return phrase
        parts = _words_value(words)
        if parts is None:
            return phrase
        return " ".join(f"{v} {unit}" if unit else str(v) for v, unit in parts)
    return _NUM_RX.sub(sub, text)


# "5 triệu hai trăm nghìn", "5 triệu rưỡi": digits before the unit, the tail in words.
_W = "|".join(sorted(set(_DIGITS) | set(_TENS) | set(_HUNDRED) | _SKIP, key=len, reverse=True))
_MIXED_TAIL_RX = re.compile(
    rf"(?<![\w.,])(\d+\s*(?:triệu|tr))\s+(?:(rưỡi)|((?:(?:{_W})\s+)+)(nghìn|ngàn)|((?:{_W})\s+trăm(?:\s+(?:{_W}))*))(?![\w])",
    re.IGNORECASE)


def _mixed_money(text: str) -> str:
    """Write the spoken tail after `<digits> triệu` in digits (`5 triệu 200 nghìn`); unsure phrases stay."""
    def sub(m: re.Match) -> str:
        head, half, words, unit, bare = m.groups()
        if half:
            return f"{head} 500 nghìn"
        value = _group_value((words or bare).lower().split())
        if value is None or not 0 < value < 1000:
            return m.group(0)
        return f"{head} {value} {unit or 'nghìn'}"
    return _MIXED_TAIL_RX.sub(sub, text)


# ----------------------------------------------------------------------------- units
_AREA_RX = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²|mét vuông|met vuong|m vuông|mét vuong|m vuong)\b", re.IGNORECASE)
_AREA_BARE_RX = re.compile(r"\bmét vuông\b|\bm vuông\b|\bm²", re.IGNORECASE)


def _units(text: str) -> str:
    text = _AREA_RX.sub(lambda m: f"{m.group(1)}m2", text)
    return _AREA_BARE_RX.sub("m2", text)


# ----------------------------------------------------------------------------- entry point
@lru_cache(maxsize=1)
def _pipeline():
    """core.normalization.TextNormalizer, built once without seq2seq model.
    The pipeline runs deterministic ITN and Rule-based Domain Correction."""
    from core.normalization.config import NormalizationConfig
    from core.normalization.normalizer import TextNormalizer

    return TextNormalizer(NormalizationConfig(), model=None)


def _input_pipeline(text: str) -> str:
    """core.normalization result, or the input unchanged when it fails or asks for review."""
    try:
        res = _pipeline().normalize(text)
    except Exception as exc:  # never block a customer turn on normalization
        log.warning("input normalization failed: %s", type(exc).__name__)
        return text
    return res.normalized_text if res.status == "success" and res.normalized_text else text


def normalize_text_whisper_turbo(text: str) -> str:
    """Canonical form of a customer turn transcribed by Whisper Large-v3-Turbo.
    Handles hallucination stripping, formatted phone numbers (092-9486-628),
    mixed numerical scales (5 triệu 490 ngàn), order IDs (OD 600001), and brand rewrites."""
    if not text or text.startswith("[Hệ thống:"):
        return text
    from core.normalization.whisper_normalizer import normalize_whisper_turbo_text

    # 1. Specialized Whisper Turbo normalization pass (mixed amounts first: it reads digits only)
    out = normalize_whisper_turbo_text(_mixed_money(text))
    # 2. Standard pipeline passes (teencode, numbers, units)
    out = _teencode(out)
    out = _input_pipeline(out)
    out = _numbers(out)
    out = _units(out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()


WHISPER_ENGINES = ("whisper_turbo", "whisper_cpp", "whisper", "openai/whisper-large-v3-turbo")


def normalize_text(text: str, asr_engine: str | None = None) -> str:
    """Canonical form of one customer turn, chat or ASR (see module docstring). Idempotent.
    `asr_engine` = the ASR backend of a voice turn; a Whisper one adds the Whisper normalization pass.
    The ASR_* environment is not read, so it never changes how chat text is handled."""
    if not text or text.startswith("[Hệ thống:"):
        return text

    if asr_engine in WHISPER_ENGINES:
        return normalize_text_whisper_turbo(text)

    # Check for strong Whisper Turbo indicators (e.g. YouTube credit hallucinations or hyphenated mobile phones)
    if ("ghiền mì gõ" in text.lower() or "subscribe" in text.lower() or
            re.search(r"\b0\d{2,3}-\d{3,4}-\d{3,4}\b", text)):
        return normalize_text_whisper_turbo(text)

    out = _teencode(_mixed_money(text))
    out = _input_pipeline(out)
    out = _numbers(out)  # number words core.speech leaves alone ("hai mươi tư tháng" -> 24 tháng)
    out = _units(out)
    return re.sub(r"[ \t]{2,}", " ", out).strip()
