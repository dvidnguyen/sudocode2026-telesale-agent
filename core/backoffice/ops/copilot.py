"""How the staff use copilot suggestions (C.6), per staff member: counted from the `copilot` block of sent turns. No text, no AI.

Block (gateway/copilot_routes.py): {"suggested", "edited", "author", "acknowledged", "kind", "assists", "actions"}; rows written
before 2026-11-25 have no "kind" / "assists" / "actions".
"""

from __future__ import annotations

from collections import defaultdict

COUNTS = ("turns", "as_is", "edited", "own_words", "sent_with_alerts", "fixes", "tones", "approved", "approved_edited", "refused")


def count(block: dict) -> dict[str, int]:
    out = dict.fromkeys(COUNTS, 0)
    out["turns"] = 1
    if not block.get("edited"):
        out["as_is"] = 1
    elif block.get("suggested"):
        out["edited"] = 1
    else:
        out["own_words"] = 1
    out["sent_with_alerts"] = int(bool(block.get("acknowledged")))
    assists = block.get("assists") or []
    out["fixes"], out["tones"] = assists.count("fix"), assists.count("tone")
    for a in block.get("actions") or []:
        out["approved" if a.get("approved") else "refused"] += 1
        out["approved_edited"] += int(bool(a.get("edited")))
    return out


def usage(blocks: list[dict]) -> dict:
    """{"total": counts, "staff": [{"author" (None = not logged in), **counts}]}, most turns first."""
    per: dict[str | None, dict[str, int]] = defaultdict(lambda: dict.fromkeys(COUNTS, 0))
    total = dict.fromkeys(COUNTS, 0)
    for block in blocks:
        for key, n in count(block).items():
            per[block.get("author") or None][key] += n
            total[key] += n
    staff = [{"author": author, **n} for author, n in per.items()]
    return {"total": total, "staff": sorted(staff, key=lambda s: (-s["turns"], s["author"] or "~"))}
