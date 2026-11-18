from eval.runners.cost import per_call, summarize

PRICE = (0.4, 1.6, 0.4)


def _row(sid, call, tin, tout, by_role=None):
    tok = {"input": tin, "output": tout} if tin is not None else None
    if by_role:
        tok = {**(tok or {"input": 0, "output": 0}), "by_role": by_role}
    return {"scenario_id": sid, "call": call, "_tokens": tok}


def test_per_call_sums_turns_and_counts_missing_tokens():
    rows = [_row("A", "call_1", 1000, 10), _row("A", "call_1", 2000, 20), _row("A", "call_2", None, None)]
    calls = per_call(rows)
    c = calls[("A", "call_1")]
    assert (c["turns"], c["missing"], c["metered"]) == (2, 0, 0)
    assert c["roles"]["agent"] == {"input": 3000, "output": 30, "cached": 0, "calls": 0}
    assert calls[("A", "call_2")]["missing"] == 1


def test_summarize_prices_per_million_tokens():
    rows = [_row("A", "call_1", 1_000_000, 0), _row("B", "call_1", 0, 1_000_000)]
    s = summarize(rows, {}, PRICE)
    assert s["calls"] == 2
    assert s["usd_total"] == 2.0
    assert s["usd_per_call_mean"] == 1.0
    assert s["usd_per_call_p95"] == 1.6
    assert summarize(rows, {}, PRICE, overhead=0.5)["usd_total"] == 3.0


def test_by_role_replaces_message_tokens_and_prices_cache_and_roles():
    m = 1_000_000
    rows = [
        _row("A", "call_1", 5, 5, by_role={"agent": {"input": m, "output": 0, "cached": m // 2, "calls": 2},
                                          "observer": {"input": m, "output": 0, "cached": 0, "calls": 1}}),
        _row("A", "call_1", None, None, by_role={"extractor": {"input": 0, "output": m, "cached": 0, "calls": 1}}),
    ]
    s = summarize(rows, {"observer": (0.1, 0.4, 0.1)}, (0.4, 1.6, 0.1))
    # agent: 0.5M × 0.4 + 0.5M cached × 0.1 = 0.25; observer 0.1; extractor 1.6
    assert s["by_role"]["agent"]["usd"] == 0.25
    assert s["by_role"]["observer"]["usd"] == 0.1
    assert s["usd_total"] == 1.95
    assert s["turns_all_roles"] == 2
    assert list(s["by_role"]) == ["agent", "observer", "extractor"]
