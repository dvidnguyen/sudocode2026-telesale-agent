"""Counts of copilot usage per staff member (pure)."""

from core.backoffice.ops.copilot import usage


def test_usage_counts_per_staff_and_reads_old_rows():
    old = {"suggested": "Dạ", "edited": False, "author": None, "acknowledged": []}  # before 2026-11-25
    rows = [old,
            {"suggested": "Dạ", "edited": True, "author": "An", "acknowledged": ["price"], "kind": "reply",
             "assists": ["fix", "tone", "fix"], "actions": [{"tool": "order__create", "approved": True, "edited": ["address"]}]},
            {"suggested": "", "edited": True, "author": "An", "acknowledged": [], "kind": "action", "assists": [],
             "actions": [{"tool": "order__create", "approved": False, "edited": []}]}]
    out = usage(rows)
    assert [s["author"] for s in out["staff"]] == ["An", None]
    an = out["staff"][0]
    assert (an["turns"], an["as_is"], an["edited"], an["own_words"]) == (2, 0, 1, 1)
    assert (an["fixes"], an["tones"], an["sent_with_alerts"]) == (2, 1, 1)
    assert (an["approved"], an["approved_edited"], an["refused"]) == (1, 1, 1)
    assert out["total"]["turns"] == 3 and usage([])["staff"] == []
