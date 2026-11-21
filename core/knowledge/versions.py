"""Policy version by order date, computed in code so the model does not have to.

BTC's `policy/changelog.md` lists each change as `## [CL-xx] DD/MM/YYYY — title` and a body with "old → **new**"
and "**new** (trước: old)" pairs. When the customer names the date of an order ("đơn tạo 28/09", "mua tháng
9/2026"), `version_note` compares it with the effective date of every entry that concerns the retrieved docs
and tells the agent which version applies, with that version's numbers. The model only has to say it: the
changelog line "14 → 7 ngày" alone was not turned into the old 14-day limit (qa_labeled Q43).
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path

from config.env import optional_env
from core.btc.mock_tools import btc_dir

ENTRY_RX = re.compile(r"^## \[(CL-\d+)\]\s*(\d{1,2})/(\d{1,2})/(\d{4})\s*[—–-]\s*(.+?)\s*$", re.M)
SEGMENT_RX = re.compile(r";\s*|\.\s+")
LEAD_RX = re.compile(r"^(?:thay đổi|lưu ý)\s*:\s*", re.I)
ARROW_RX = re.compile(r"^(?P<field>.+?)\s+(?P<old>\d[\d.,–]*)\s*→\s*\*{0,2}(?P<new>[^*(]+?)\*{0,2}\s*(?:\(.*\))?$")
BOLD_BEFORE_RX = re.compile(r"^(?P<field>.+?)\s+\*\*(?P<new>[^*]+)\*\*\s*\(trước:\s*(?P<old>[^)]+)\)")
PLAIN_BEFORE_RX = re.compile(r"^(?P<field>.+?)\s+(?P<new>(?:dưới|trên|từ|tối đa|tối thiểu)?\s*\d[\d.,–]*\s*\S*)\s*\(trước:\s*(?P<old>[^)]+)\)")
NEW_TAIL_RX = re.compile(r"\s+(?:cho|kể từ|với|áp dụng)\s.*$")
# Which docs an entry concerns: a word of its title → part of the policy file name.
TOPIC = {"đổi trả": "doi-tra", "khuyến mãi": "khuyen-mai", "vận chuyển": "van-chuyen", "bảo hành": "bao-hanh",
         "ngừng bán": "spec-"}

# Order dates in a customer turn: "28/09/2026", "28/09", "tháng 9/2026", "tháng 9", within reach of an order cue.
DATE_RX = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?![\d/])")
MONTH_RX = re.compile(r"tháng\s+(\d{1,2})(?:/(\d{4}))?(?![\d/])", re.I)
ORDER_CUE_RX = re.compile(r"(?:đơn|tạo|đặt|mua|lên đơn|nhận hàng|giao)\b[^.?!]{0,40}$", re.I)


@dataclass(frozen=True)
class Change:
    chunk_id: str
    effective: date
    title: str
    pairs: tuple[tuple[str, str, str], ...]  # (field, old, new)
    body: str

    def concerns(self, docs: list[dict]) -> bool:
        """The entry's own chunk is among the docs, or a doc comes from the policy file the title names."""
        slugs = [slug for word, slug in TOPIC.items() if word in self.title.lower()]
        for d in docs:
            if d.get("chunk_id") == self.chunk_id or any(s in (d.get("source_file") or "") for s in slugs):
                return True
        return False


def changelog_path() -> Path:
    return Path(optional_env("HARNESS_CHANGELOG", str(btc_dir() / "policy" / "changelog.md")))


def parse_changelog(text: str) -> list[Change]:
    entries = list(ENTRY_RX.finditer(text))
    changes = []
    for i, m in enumerate(entries):
        body = text[m.end(): entries[i + 1].start() if i + 1 < len(entries) else len(text)].strip()
        changes.append(Change(m.group(1), date(int(m.group(4)), int(m.group(3)), int(m.group(2))), m.group(5),
                              tuple(_pairs(body)), body))
    return changes


def _pairs(body: str) -> list[tuple[str, str, str]]:
    pairs = []
    for seg in SEGMENT_RX.split(body):
        seg = LEAD_RX.sub("", seg.strip())
        if m := ARROW_RX.match(seg):
            new = NEW_TAIL_RX.sub("", m["new"].strip())
            unit = re.sub(r"^[\d.,–\s]+", "", new)  # "14 → 7 ngày": the old value takes the unit of the new one
            pairs.append((m["field"].strip(), f"{m['old']} {unit}".strip(), new))
        elif m := BOLD_BEFORE_RX.match(seg) or PLAIN_BEFORE_RX.match(seg):
            pairs.append((m["field"].strip(), m["old"].strip(), m["new"].strip()))
    return pairs


@lru_cache(maxsize=4)
def _changes(path: str) -> tuple[Change, ...]:
    p = Path(path)
    return tuple(parse_changelog(p.read_text(encoding="utf-8"))) if p.exists() else ()


def changes() -> tuple[Change, ...]:
    return _changes(str(changelog_path()))


def order_span(text: str, on: date) -> tuple[date, date, str] | None:
    """(first day, last day, as said) of the order date named in `text`, or None.

    Only a date within reach of an order cue counts ("đơn tạo ngày 28/09", "mua tháng 9/2026"); a day/month
    without a year takes the year of the call date and is ignored when it would lie in the future.
    """
    found: list[tuple[date, date, str]] = []
    for m in MONTH_RX.finditer(text):
        month, year = int(m.group(1)), int(m.group(2) or on.year)
        if 1 <= month <= 12 and ORDER_CUE_RX.search(text[: m.start()]):
            first = date(year, month, 1)
            if first <= on:
                found.append((first, date(year, month, calendar.monthrange(year, month)[1]), m.group(0)))
    for m in DATE_RX.finditer(text):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3) or on.year)
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        if d <= on and ORDER_CUE_RX.search(text[: m.start()]):
            found.append((d, d, m.group(0)))
    return min(found, key=lambda f: f[0]) if found else None


def version_note(text: str, docs: list[dict], on: str | date | None) -> str:
    """Prompt section telling which policy version applies to the order date named in `text`; "" when none."""
    if not text or not docs or not on:
        return ""
    call_date = date.fromisoformat(on) if isinstance(on, str) else on
    span = order_span(text, call_date)
    if not span:
        return ""
    first, last, said = span
    lines = []
    for ch in changes():
        if not ch.concerns(docs):
            continue
        eff = ch.effective.strftime("%d/%m/%Y")
        if last < ch.effective:
            terms = "; ".join(f"{f} {old} (bản mới: {new})" for f, old, new in ch.pairs) or f"thay đổi của bản mới: {ch.body}"
            lines.append(f"- Đơn tạo {said} là trước {eff} ({ch.title}) → áp dụng BẢN CŨ: {terms}. "
                         "Trả lời theo số của bản cũ, nói rõ là theo chính sách lúc đặt đơn.")
        elif first >= ch.effective:
            terms = "; ".join(f"{f} {new}" for f, _, new in ch.pairs)
            lines.append(f"- Đơn tạo {said} là từ {eff} ({ch.title}) → áp dụng bản hiện hành"
                         + (f": {terms}." if terms else "."))
    if not lines:
        return ""
    return "## Phiên bản chính sách theo ngày đơn (hệ thống đã so ngày với changelog)\n" + "\n".join(lines)
