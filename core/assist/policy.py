"""Policy facts for the assist checks, read from BTC's policy docs at first use.

Every fact keeps the `chunk_id` it comes from, so an alert can quote the rule. Values are parsed from the docs (a new
BTC package changes them); `tests/test_policy.py` pins what the current docs say, so a format change fails loudly
instead of silently disabling a check. Internal (`NOI-BO`) and expired (`HET-HIEU-LUC`) files are never read.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from pathlib import Path

from core.btc.mock_tools import btc_dir

SECTION_RX = re.compile(r"^## \[([A-Z]+-\d+)\]\s*(.+?)\s*$", re.M)
SKIP_FILES = ("NOI-BO", "HET-HIEU-LUC", "changelog")
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ nhật")


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    title: str
    text: str
    file: str

    def excerpt(self, limit: int = 240) -> str:
        flat = re.sub(r"\s+", " ", self.text.replace("**", "")).strip()
        return flat if len(flat) <= limit else flat[: limit - 1].rsplit(" ", 1)[0] + "…"


@dataclass
class Hours:
    """Call-centre opening hours (LN-01) and the days that differ (LN-02)."""

    weekday: tuple[time, time] = (time(8), time(21))  # Monday–Saturday
    sunday: tuple[time, time] = (time(9), time(18))
    closed: dict[date, date] = field(default_factory=dict)  # closed day → day a callback moves to
    special: dict[date, tuple[time, time]] = field(default_factory=dict)

    def window(self, day: date) -> tuple[time, time] | None:
        if day in self.closed:
            return None
        if day in self.special:
            return self.special[day]
        return self.sunday if day.weekday() == 6 else self.weekday

    def is_open(self, at: datetime) -> bool:
        w = self.window(at.date())
        return bool(w) and w[0] <= at.time() < w[1]

    def next_open(self, at: datetime) -> datetime:
        """`at` when the centre is open then, else the start of the next open window (a closed day moves on)."""
        for _ in range(14):
            w = self.window(at.date())
            if w and at.time() < w[1]:
                return at if at.time() >= w[0] else datetime.combine(at.date(), w[0])
            at = datetime.combine(at.date() + timedelta(days=1), time(0))
        return at


@dataclass
class Policy:
    chunks: dict[str, Chunk]
    return_days: int | None = None  # DT-01
    defect_days: int | None = None  # DT-01 / DT-05: manufacturer-defect replacement window
    return_days_before: tuple[int, date] | None = None  # CL-01: the old window and the date it ended
    exchange_fee_vnd: int | None = None  # DT-03: from the second exchange; the first one is free
    refund_days: tuple[int, int] | None = None  # DT-04 (working days)
    delivery_days: tuple[int, int] | None = None  # VC-01: fastest .. slowest region (working days)
    freeship_min_vnd: int | None = None  # VC-02: other categories
    freeship_mom_min_vnd: int | None = None  # VC-02: mẹ & bé (MOM-FREESHIP)
    cod_max_vnd: int | None = None  # VC-03: COD only below this
    installment: bool = True  # VC-04 says "chưa hỗ trợ trả góp" → False
    hours: Hours = field(default_factory=Hours)

    def cite(self, chunk_id: str) -> dict | None:
        c = self.chunks.get(chunk_id)
        return {"chunk_id": c.chunk_id, "title": c.title, "file": c.file, "excerpt": c.excerpt()} if c else None


def _money(text: str) -> int:
    return int(re.sub(r"\D", "", text))


def parse_chunks(policy_dir: Path) -> dict[str, Chunk]:
    chunks = {}
    for path in sorted(policy_dir.glob("*.md")):
        if any(s in path.name for s in SKIP_FILES):
            continue
        text = path.read_text(encoding="utf-8")
        heads = list(SECTION_RX.finditer(text))
        for i, m in enumerate(heads):
            body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()
            chunks[m.group(1)] = Chunk(m.group(1), m.group(2), body, path.name)
    return chunks


def _hours(chunks: dict[str, Chunk]) -> Hours:
    hours = Hours()
    if ln1 := chunks.get("LN-01"):
        if m := re.search(r"Thứ Hai\s*[–-]\s*Thứ Bảy:\s*(\d{2}):(\d{2})\s*[–-]\s*(\d{2}):(\d{2})", ln1.text):
            hours.weekday = (time(int(m[1]), int(m[2])), time(int(m[3]), int(m[4])))
        if m := re.search(r"Chủ nhật:\s*(\d{2}):(\d{2})\s*[–-]\s*(\d{2}):(\d{2})", ln1.text):
            hours.sunday = (time(int(m[1]), int(m[2])), time(int(m[3]), int(m[4])))
    if ln2 := chunks.get("LN-02"):
        for line in ln2.text.splitlines():
            dates = [date(int(y), int(mo), int(d)) for d, mo, y in re.findall(r"(\d{2})/(\d{2})/(\d{4})", line)]
            if not dates:
                continue
            low = line.lower()
            if "nghỉ" in low and ("không hoạt động" in low or "nghỉ tết" in low or "toàn công ty nghỉ" in low):
                hours.closed[dates[0]] = dates[1] if len(dates) > 1 else dates[0] + timedelta(days=1)
            elif m := re.search(r"mở\s*(\d{2}):(\d{2})\s*[–-]\s*(\d{2}):(\d{2})", line):
                hours.special[dates[0]] = (time(int(m[1]), int(m[2])), time(int(m[3]), int(m[4])))
    return hours


def parse_policy(policy_dir: Path) -> Policy:
    chunks = parse_chunks(policy_dir)
    p = Policy(chunks=chunks, hours=_hours(chunks))
    if dt1 := chunks.get("DT-01"):
        days = [int(x) for x in re.findall(r"\*\*(\d+) ngày\*\*", dt1.text)]
        p.return_days = days[0] if days else None
        p.defect_days = days[1] if len(days) > 1 else None
    if dt3 := chunks.get("DT-03"):
        if m := re.search(r"(\d{1,3}(?:\.\d{3})+)đ", dt3.text):
            p.exchange_fee_vnd = _money(m[1])
    if dt4 := chunks.get("DT-04"):
        if m := re.search(r"(\d+)\s*[–-]\s*(\d+) ngày làm việc", dt4.text):
            p.refund_days = (int(m[1]), int(m[2]))
    if vc1 := chunks.get("VC-01"):
        spans = [(int(a), int(b)) for a, b in re.findall(r"\|\s*(\d+)\s*[–-]\s*(\d+)\s*\|", vc1.text)]
        if spans:
            p.delivery_days = (min(a for a, _ in spans), max(b for _, b in spans))
    if vc2 := chunks.get("VC-02"):
        amounts = [_money(x) for x in re.findall(r"(\d{1,3}(?:\.\d{3})+)đ", vc2.text)]
        if m := re.search(r"Đơn từ \*\*(\d{1,3}(?:\.\d{3})+)đ\*\*", vc2.text):
            p.freeship_mom_min_vnd = _money(m[1])
        if m := re.search(r"miễn phí với đơn từ (\d{1,3}(?:\.\d{3})+)đ", vc2.text):
            p.freeship_min_vnd = _money(m[1])
        elif amounts:
            p.freeship_min_vnd = max(amounts)
    if vc3 := chunks.get("VC-03"):
        if m := re.search(r"đơn dưới (\d{1,3}(?:\.\d{3})+)đ", vc3.text):
            p.cod_max_vnd = _money(m[1])
    if vc4 := chunks.get("VC-04"):
        p.installment = not re.search(r"chưa hỗ trợ\s*\**\s*trả góp", vc4.text, re.I)
    changelog = policy_dir / "changelog.md"
    if changelog.exists():
        from core.knowledge.versions import parse_changelog

        for change in parse_changelog(changelog.read_text(encoding="utf-8")):
            for name, old, _new in change.pairs:
                if "đổi trả" in name.lower() and (m := re.match(r"(\d+)", old)):
                    p.return_days_before = (int(m[1]), change.effective)
    return p


@lru_cache(maxsize=1)
def policy() -> Policy:
    return parse_policy(btc_dir() / "policy")
