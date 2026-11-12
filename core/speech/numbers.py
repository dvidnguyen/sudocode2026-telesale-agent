"""Read Vietnamese numbers aloud, by dialect.

Dialect only changes two words: thousand (Bắc "nghìn", Nam "ngàn") and the zero tens
filler (Bắc "linh", Nam "lẻ"). Everything else is shared.
"""

from __future__ import annotations

import re
from typing import Literal

Dialect = Literal["bac", "nam"]

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
_SCALES = ["", "{thousand}", "triệu", "tỷ"]


def _words(dialect: Dialect) -> tuple[str, str]:
    """(thousand, zero-tens filler) for a dialect."""
    return ("ngàn", "lẻ") if dialect == "nam" else ("nghìn", "linh")


def _read_triple(n: int, full: bool, filler: str) -> list[str]:
    """Words for 0..999. full=True: not the leading group, so 5 -> "không trăm linh năm"."""
    hundreds, tens, units = n // 100, (n // 10) % 10, n % 10
    out: list[str] = []
    if hundreds or full:
        out += [DIGITS[hundreds], "trăm"]
    if tens == 0:
        if units:
            if out:
                out.append(filler)
            out.append(DIGITS[units])
        return out
    if tens == 1:
        out.append("mười")
    else:
        out += [DIGITS[tens], "mươi"]
    if units == 1:
        out.append("mốt" if tens > 1 else "một")
    elif units == 4:
        out.append("tư" if tens > 1 else "bốn")
    elif units == 5:
        out.append("lăm")
    elif units:
        out.append(DIGITS[units])
    return out


def read_int(n: int, dialect: Dialect = "bac") -> str:
    """Integer as words. 4890000 -> "bốn triệu tám trăm chín mươi nghìn"."""
    if n < 0:
        return "âm " + read_int(-n, dialect)
    if n == 0:
        return "không"
    thousand, filler = _words(dialect)
    groups: list[int] = []
    while n:
        groups.append(n % 1000)
        n //= 1000
    if len(groups) > len(_SCALES):
        return read_digits(str(sum(g * 1000**i for i, g in enumerate(groups))))
    out: list[str] = []
    top = len(groups) - 1
    for i in range(top, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        out += _read_triple(g, full=i != top, filler=filler)
        if i:
            out.append(_SCALES[i].format(thousand=thousand))
    return " ".join(out)


def read_digits(s: str) -> str:
    """Digit by digit, for phones and long codes. "0912" -> "không chín một hai"."""
    return " ".join(DIGITS[int(c)] for c in s if c.isdigit())


def is_grouped_int(s: str) -> bool:
    """Thousands groups with "." or "," as ASR writes them: 1.590.000, 1,590,000, 4,890.000."""
    return re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s) is not None


def read_number(s: str, dialect: Dialect = "bac") -> str:
    """Integer or decimal with "," or "." as the decimal mark. "6.2" -> "sáu phẩy hai".
    Groups of exactly three digits are thousands separators, not decimals."""
    if is_grouped_int(s):
        return read_int(int(re.sub(r"[.,]", "", s)), dialect)
    for mark in (",", "."):
        if mark in s:
            whole, frac = s.split(mark, 1)
            frac = re.sub(r"\D", "", frac)
            frac_words = read_int(int(frac), dialect) if not frac.startswith("0") else read_digits(frac)
            return f"{read_int(int(whole or 0), dialect)} phẩy {frac_words}"
    if len(s) > 1 and s.startswith("0"):
        return read_digits(s)
    return read_int(int(s), dialect)
