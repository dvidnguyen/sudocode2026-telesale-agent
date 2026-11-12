from eval.runners.cost import per_call, summarize


def _row(sid, call, tin, tout):
    return {"scenario_id": sid, "call": call, "_tokens": {"input": tin, "output": tout} if tin is not None else None}


def test_per_call_sums_turns_and_counts_missing_tokens():
    rows = [_row("A", "call_1", 1000, 10), _row("A", "call_1", 2000, 20), _row("A", "call_2", None, None)]
    calls = per_call(rows)
    assert calls[("A", "call_1")] == {"turns": 2, "input": 3000, "output": 30, "missing": 0}
    assert calls[("A", "call_2")]["missing"] == 1


def test_summarize_prices_per_million_tokens():
    rows = [_row("A", "call_1", 1_000_000, 0), _row("B", "call_1", 0, 1_000_000)]
    s = summarize(rows, price_in=0.4, price_out=1.6)
    assert s["calls"] == 2
    assert s["usd_total"] == 2.0
    assert s["usd_per_call_mean"] == 1.0
    assert s["usd_per_call_p95"] == 1.6
    assert summarize(rows, 0.4, 1.6, overhead=0.5)["usd_total"] == 3.0
