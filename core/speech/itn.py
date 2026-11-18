"""Inverse text normalization: spoken Vietnamese (ASR output) back to written numbers, codes and names.

itn("giá năm triệu rưỡi, mã ô đê sáu trăm ngàn không trăm lẻ một") -> "giá 5.500.000đ, mã OD600001"

Conservative on purpose: only spans that are clearly money, phone, order id, date, time, area or a known
product name are rewritten. A bare small number ("hai người", "một chút") stays as words.
Pair with core.speech.entities.extract_entities(itn(text), ...) to get entities.
"""

from __future__ import annotations

import re
from functools import lru_cache

from core.speech.tn import load_lexicon, normalize, to_24h

DIGIT = {"không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5, "nhăm": 5,
         "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9}
PHONE_DIGIT = {"không": 0, "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "bẩy": 7,
               "tám": 8, "chín": 9}
SCALE = {"nghìn": 1000, "ngàn": 1000, "k": 1000, "triệu": 1_000_000, "tr": 1_000_000, "củ": 1_000_000,
         "tỷ": 1_000_000_000, "tỉ": 1_000_000_000}
DAYPARTS = {"sáng", "trưa", "chiều", "tối", "đêm"}
# Words after "một" that make it "a little", not a price tail ("chín triệu một chút").
AMOUNT_WORDS = {"chút", "tí", "xíu", "ít"}
_WORD = re.compile(r"\w+")
_TOKEN = re.compile(r"\w+|[,.;:?!]")  # punctuation is kept as a token so a number never runs across it


# ── number words ──────────────────────────────────────────────────────────────

def _digit(ws: list[str], k: int) -> int | None:
    return DIGIT.get(ws[k]) if k < len(ws) else None


def _chunk(ws: list[str], k: int) -> tuple[int, int, int] | None:
    """Value 0..999 starting at k -> (value, next index, bare digit count). bare > 0 means the chunk was
    only 1-2 digit words with no "trăm/mươi/mười" (colloquial tails like "bốn triệu tám")."""
    start, h, t, u, bare = k, None, None, None, 0
    if k < len(ws) and ws[k] == "trăm":  # "trăm ngàn" = 100k
        h, k = 1, k + 1
    elif _digit(ws, k) is not None and k + 1 < len(ws) and ws[k + 1] == "trăm":
        h, k = _digit(ws, k), k + 2
    if k < len(ws) and ws[k] == "mười":
        t, k = 1, k + 1
    elif _digit(ws, k) is not None and k + 1 < len(ws) and ws[k + 1] in ("mươi", "chục"):
        t, k = _digit(ws, k), k + 2
    elif k < len(ws) and ws[k] in ("linh", "lẻ") and _digit(ws, k + 1) is not None:
        t, u, k = 0, _digit(ws, k + 1), k + 2
    elif h is not None and k < len(ws) and ws[k] == "rưỡi":  # "hai trăm rưỡi" = 250
        t, k = 5, k + 1
    if u is None and _digit(ws, k) is not None and not (k + 1 < len(ws) and ws[k + 1] in ("trăm", "mươi", "chục")):
        if h is not None and t is None:
            # "hai trăm bốn chín" = 249, "hai trăm tư" = 240
            if _digit(ws, k + 1) is not None and not (k + 2 < len(ws) and ws[k + 2] in ("trăm", "mươi", "chục")):
                t, u, k = _digit(ws, k), _digit(ws, k + 1), k + 2
            else:
                t, k = _digit(ws, k), k + 1
        elif h is None and t is None:
            u, k, bare = _digit(ws, k), k + 1, 1
            if _digit(ws, k) is not None and not (k + 1 < len(ws) and ws[k + 1] in ("trăm", "mươi", "chục")):
                u, k, bare = u * 10 + _digit(ws, k), k + 1, 2  # "tám lăm" after a scale = 85
        else:
            u, k = _digit(ws, k), k + 1
    if k == start:
        return None
    return (h or 0) * 100 + (t or 0) * 10 + (u or 0), k, bare


def parse_number(ws: list[str], i: int) -> tuple[int, int, bool] | None:
    """(value, next index, has_scale) for the number words at i, or None."""
    value, k, last_scale, has_scale = 0, i, None, False
    while True:
        # Colloquial after millions: e.g. "bốn triệu tám chín mươi" -> 4.890.000đ
        if last_scale and last_scale >= 1_000_000:
            d = _digit(ws, k)
            if d is not None and k + 1 < len(ws):
                tens = _chunk(ws, k + 1)
                if tens is not None:
                    tens_val, tens_k, _ = tens
                    if 10 <= tens_val <= 99:
                        value = value + (d * 100 + tens_val) * 1000
                        k = tens_k
                        if k < len(ws) and ws[k] in ("nghìn", "ngàn"):
                            k += 1
                        break
        got = _chunk(ws, k)
        if got is None:
            if last_scale and k < len(ws) and ws[k] == "rưỡi":
                value, k = value + last_scale // 2, k + 1
            break
        chunk, k2, bare = got
        # decimal before a scale: "một phẩy năm triệu"
        if k2 + 1 < len(ws) and ws[k2] == "phẩy" and _digit(ws, k2 + 1) is not None:
            j, frac = k2 + 1, ""
            whole = _chunk(ws, j)
            if whole and not whole[2]:  # "một phẩy bảy mươi lăm triệu": fraction read as a number (TN reads 1,75 so)
                frac, j = str(whole[0]), whole[1]
            else:  # "một phẩy năm triệu", "một phẩy không năm triệu": digit by digit
                while _digit(ws, j) is not None:
                    frac, j = frac + str(_digit(ws, j)), j + 1
            if j < len(ws) and ws[j] in SCALE:
                return value + round(float(f"{chunk}.{frac}") * SCALE[ws[j]]), j + 1, True
            break
        if k2 < len(ws) and ws[k2] in SCALE and (last_scale is None or SCALE[ws[k2]] < last_scale):
            last_scale, has_scale = SCALE[ws[k2]], True
            value, k = value + chunk * last_scale, k2 + 1
            if k < len(ws) and ws[k] == "rưỡi":
                value, k = value + last_scale // 2, k + 1
                break
            continue
        if last_scale and bare:
            # "bốn triệu tám" = 4.800.000, "năm nghìn hai" = 5.200; but in "...mốt ngàn hai bộ tất"
            # the "hai" belongs to the next phrase, so it is left unread
            if k2 < len(ws) and ws[k2] in AMOUNT_WORDS:  # "chín triệu một chút" = 9.000.000
                break
            if last_scale >= 1_000_000 or value < 100_000:
                value, k = value + chunk * last_scale // (10 ** bare), k2
        elif last_scale and last_scale >= 1_000_000 and chunk >= 100:
            value, k = value + chunk * 1000, k2  # "bốn triệu tám trăm chín mươi" = 4.890.000
        else:
            value, k = value + chunk, k2
        break
    if k == i:
        return None
    return value, k, has_scale


def parse_month(ws: list[str], k: int) -> tuple[int, int] | None:
    """(month, next index) after "tháng". "mười năm" here is October + year marker, not 15."""
    w = ws[k] if k < len(ws) else None
    if w == "mười":
        if k + 1 < len(ws) and ws[k + 1] in ("một", "hai"):
            return 10 + DIGIT[ws[k + 1]], k + 2
        return 10, k + 1
    if w == "giêng":
        return 1, k + 1
    if w == "chạp":
        return 12, k + 1
    if w in DIGIT and DIGIT[w] >= 1:
        return DIGIT[w], k + 1
    return None


# ── phrases from the lexicon ─────────────────────────────────────────────────

@lru_cache(maxsize=1)
def rewrites() -> dict[tuple[str, ...], str]:
    """Spoken word sequence -> written text. Built from lexicon terms (their spoken forms in both dialects,
    2+ words only, so a lone common word is never rewritten) plus the explicit itn_aliases."""
    lex = load_lexicon()
    out: dict[tuple[str, ...], str] = {}
    for term, spoken in lex["terms"].items():
        if term in lex.get("itn_skip", []):
            continue
        spoken_list = spoken if isinstance(spoken, list) else [spoken]
        for form in spoken_list:
            for dialect in ("bac", "nam"):
                words = tuple(w.lower() for w in _WORD.findall(normalize(form, dialect).text))
                if len(words) >= 2:
                    out.setdefault(words, term)
    for spoken, written in lex.get("itn_aliases", {}).items():
        out[tuple(_WORD.findall(spoken.lower()))] = written
    return out


_QUESTION_END = {None, "đồng", "?", ".", ",", "ạ", "a", "à", "ha", "hả", "hở", "nhỉ", "nhé", "nha", "vậy", "em",
                 "anh", "chị", "shop", "bạn", "ơi", "hông", "hen"}


def _cod_words(ws: list[str], i: int) -> int:
    """How many words at i spell COD the way people or ASR write it: cê ô đê, xê ô đê, c o d, co đê, cod, seo đê, seo đen."""
    if ws[i] == "cod":
        return 1
    if ws[i] in ("cê", "xê", "c", "co", "cơ", "sê") and ws[i + 1:i + 2] in (["ô"], ["o"]) \
            and ws[i + 2:i + 3] in (["đê"], ["d"], ["dê"], ["đ"]):
        return 3
    if ws[i] in ("co", "cô", "seo") and ws[i + 1:i + 2] in (["đê"], ["d"], ["đen"]):
        return 2
    if i > 0 and ws[i - 1] in ("toán", "nhận", "thanh") and ws[i] == "co":
        return 1
    return 0


def _order_prefix(ws: list[str], i: int) -> int:
    """Words at i that say the order-id prefix: ô đê, o đê, od, ô d, o d, ồ đê, ồ d."""
    if ws[i] == "od":
        return 1
    return 2 if ws[i:i + 2] in (["ô", "đê"], ["o", "đê"], ["ô", "d"], ["o", "d"], ["ồ", "đê"], ["ồ", "d"]) else 0


def _clean_asr_noise(text: str) -> str:
    # Collapse repetitive word loops (excluding digits in phone numbers / amounts)
    # "nhẫn nhẫn nhẫn..." -> "nhẫn"
    def _collapse(m: re.Match) -> str:
        word = m.group(1).lower()
        if word in DIGIT or word in ("không", "linh", "lẻ", "chục", "trăm", "nghìn", "ngàn", "triệu"):
            return m.group(0)
        return m.group(1)

    text = re.sub(r"\b(\w+)(?:\s+\1){3,}\b", _collapse, text)
    # Collapse trailing ASR hallucination loops: "a... t. t. t. t." -> ""
    text = re.sub(r"(?:\s*[a-z]\s*\.){4,}", "", text)
    text = re.sub(r"\.{4,}", "...", text)
    return text


def _fmt_money(v: int) -> str:
    return f"{v:,}".replace(",", ".") + "đ"


# ── main ─────────────────────────────────────────────────────────────────────

def itn(text: str) -> str:
    """Rewrite spoken numbers, codes and product names in text to their written form."""
    text = _clean_asr_noise(text)
    toks = [(m.group(0).lower(), m.start(), m.end()) for m in _TOKEN.finditer(text)]
    ws = [t[0] for t in toks]
    table = rewrites()
    longest = max((len(k) for k in table), default=1)
    edits: list[tuple[int, int, str]] = []  # (word start, word end exclusive, replacement)
    i = 0
    while i < len(ws):
        # COD: "cê ô đê không đồng" = COD 0đ, "cê ô đê không?" = asking about COD, else COD-0 promo
        if n := _cod_words(ws, i):
            after = ws[i + n + 1] if i + n + 1 < len(ws) else None
            # "không đồng" is the 0đ fee; "không" at the end, before "?" or before a question particle
            # ("có ship COD không ạ / a / em") is a question; otherwise ("COD-0 và tặng") the promo code
            promo = i + n < len(ws) and ws[i + n] == "không" and after not in _QUESTION_END
            edits.append((i, i + n + 1, "COD-0") if promo else (i, i + n, "COD"))
            i += n + 1 if promo else n
            continue
        # order id: "ô đê" + number
        if (n := _order_prefix(ws, i)):
            got = parse_number(ws, i + n)
            if got:
                edits.append((i, got[1], f"OD{got[0]}"))
                i = got[1]
                continue
            # digit-by-digit: e.g. "sáu không không không không..."
            j = i + n
            digits = []
            while j < len(ws) and (ws[j] in DIGIT or ws[j] in ("không", "mười")):
                if ws[j] in DIGIT:
                    digits.append(str(DIGIT[ws[j]]))
                    j += 1
                elif ws[j] == "không":
                    digits.append("0")
                    j += 1
                elif ws[j] == "mười":
                    digits.append("10")
                    j += 1
                else:
                    break
            if len(digits) >= 4:
                edits.append((i, j, f"OD{''.join(digits)}"))
                i = j
                continue
        # lexicon phrases, longest first
        hit = next(((n, table[tuple(ws[i:i + n])]) for n in range(min(longest, len(ws) - i), 0, -1)
                    if tuple(ws[i:i + n]) in table), None)
        if hit:
            edits.append((i, i + hit[0], hit[1]))
            i += hit[0]
            continue
        # 9+ digit words in a row: phone (10-11 from 0) or account number; written as digits
        j = i
        while j < len(ws) and ws[j] in PHONE_DIGIT:
            j += 1
        if j - i >= 9:
            edits.append((i, j, "".join(str(PHONE_DIGIT[w]) for w in ws[i:j])))
            i = j
            continue
        got = parse_number(ws, i) if (ws[i] in DIGIT or ws[i] in ("mười", "trăm")) else None
        if got is None:
            i += 1
            continue
        value, j, has_scale = got
        nxt = ws[j] if j < len(ws) else None
        # ranges: "chín đến mười một giờ", "hai mươi ba đến hai mươi bảy tháng mười"
        if nxt in ("đến", "tới") and (got2 := parse_number(ws, j + 1)):
            v2, j2, _ = got2
            if j2 < len(ws) and ws[j2] == "giờ":
                edits.append((i, j2 + 1, f"{value}-{v2}h"))
                i = j2 + 1
                continue
            if j2 + 1 < len(ws) and ws[j2] == "tháng" and (m := parse_month(ws, j2 + 1)):
                edits.append((i, m[1], f"{value}–{v2}/{m[0]}"))
                i = m[1]
                continue
        if nxt == "giờ" and value <= 23 and not has_scale:
            k, minute = j + 1, 0
            if k < len(ws) and ws[k] == "rưỡi":
                minute, k = 30, k + 1
            elif (mm := parse_number(ws, k)) and mm[0] <= 59 and not mm[2]:
                minute, k = mm[0], mm[1]
                if k < len(ws) and ws[k] == "phút":
                    k += 1
            part = ws[k] if k < len(ws) and ws[k] in DAYPARTS else None
            edits.append((i, k, f"{to_24h(value, part)}:{minute:02d}"))
            i = k
            continue
        if nxt == "tháng" and 1 <= value <= 31 and not has_scale and (m := parse_month(ws, j + 1)):
            k, written = m[1], f"{value}/{m[0]}"
            if k < len(ws) and ws[k] == "năm" and (y := parse_number(ws, k + 1)) and 1900 <= y[0] <= 2100:
                k, written = y[1], f"{written}/{y[0]}"
            edits.append((i, k, written))
            i = k
            continue
        if ws[j:j + 2] == ["mét", "vuông"] and not has_scale:
            edits.append((i, j + 2, f"{value}m²"))
            i = j + 2
            continue
        if has_scale or nxt in ("đồng", "đ", "vnđ"):
            end = j + 1 if nxt in ("đồng", "đ", "vnđ") else j
            edits.append((i, end, _fmt_money(value)))
            i = end
            continue
        i = j  # a bare number: keep the words
    return _apply(text, toks, edits)


def _apply(text: str, toks: list[tuple[str, int, int]], edits: list[tuple[int, int, str]]) -> str:
    out, pos = [], 0
    for a, b, written in edits:
        out.append(text[pos:toks[a][1]])
        out.append(written)
        pos = toks[b - 1][2]
    out.append(text[pos:])
    return "".join(out)
