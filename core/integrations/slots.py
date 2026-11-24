"""Callback slots: is a time free on the team calendar, and the nearest free ones (Google Calendar, part C).

Pure code over busy intervals. Hours follow LN-01 / LN-02 (Mon–Sat 08–21, Sun 09–18, 11/11 07–23, closed
26/10/2026 and 01/01/2027). A slot is `SLOT_MINUTES` long and holds `capacity` callbacks (team-wide, no staff
allocation yet; `CALLBACK_SLOT_CAPACITY`).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

SLOT_MINUTES = 15
CLOSED = {"2026-10-26", "2027-01-01"}
LONG_DAYS = {"2026-11-11": (7, 23)}


def hours_of(day: date) -> tuple[int, int] | None:
    """(open hour, close hour) of the call centre on `day`, None when closed."""
    iso = day.isoformat()
    if iso in CLOSED:
        return None
    if iso in LONG_DAYS:
        return LONG_DAYS[iso]
    return (9, 18) if day.weekday() == 6 else (8, 21)


def local(value: str) -> datetime:
    """'2026-10-15T19:00', '…:00+07:00' or '…Z' → naive local (UTC+7) time."""
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = (dt - dt.utcoffset()).replace(tzinfo=None) + timedelta(hours=7)
    return dt


def taken(start: datetime, busy: list[tuple[str, str]]) -> int:
    """Busy intervals overlapping the slot that starts at `start`."""
    end = start + timedelta(minutes=SLOT_MINUTES)
    return sum(1 for b0, b1 in busy if local(b0) < end and local(b1) > start)


def is_free(start: datetime, busy: list[tuple[str, str]], capacity: int = 1) -> bool:
    return taken(start, busy) < capacity


def open_at(start: datetime) -> bool:
    """The whole slot falls inside the opening hours of its day."""
    hours = hours_of(start.date())
    if not hours:
        return False
    day = datetime.combine(start.date(), datetime.min.time())
    opens, closes = day + timedelta(hours=hours[0]), day + timedelta(hours=hours[1])
    return opens <= start and start + timedelta(minutes=SLOT_MINUTES) <= closes


def free_slots(start: datetime, busy: list[tuple[str, str]], capacity: int = 1, n: int = 3,
               days: int = 2) -> list[datetime]:
    """Up to `n` open, free slot starts from `start` (rounded up to the slot grid) within `days` days."""
    step = timedelta(minutes=SLOT_MINUTES)
    t = start.replace(second=0, microsecond=0)
    if t.minute % SLOT_MINUTES:
        t += timedelta(minutes=SLOT_MINUTES - t.minute % SLOT_MINUTES)
    out, limit = [], start + timedelta(days=days)
    while t < limit and len(out) < n:
        if open_at(t) and is_free(t, busy, capacity):
            out.append(t)
        t += step
    return out


def window(start: datetime, days: int = 2) -> tuple[str, str]:
    """Time range to ask free/busy for when looking for slots from `start`."""
    return start.strftime("%Y-%m-%dT%H:%M:%S"), (start + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S")
