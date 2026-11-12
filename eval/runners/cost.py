"""Cost per call from a trace (criterion 7: estimated cost per call).

Reads `_tokens` ({"input", "output"}) of each trace row, sums per call (scenario_id + call) and prices it.
`_tokens` counts the agent model only: the per-turn observer and the end-of-call extractor are not in the
trace, so the result is a lower bound for the LLM bill; `--overhead` adds a share for them when known.
No cache discount is applied (every input token at the full price), which pushes the other way.

    python -m eval.runners.cost eval/runs/<run>/full.jsonl [--price-in 0.40 --price-out 1.60] [--md out.md]

Default prices: OpenAI gpt-4.1-mini, USD per 1M tokens (input 0.40, output 1.60;
https://developers.openai.com/api/docs/models/gpt-4.1-mini, read 2026-11-12).
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path


def per_call(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """(scenario_id, call) → {"turns", "input", "output", "missing"}; `missing` = turns without `_tokens`."""
    calls: dict[tuple[str, str], dict] = defaultdict(lambda: {"turns": 0, "input": 0, "output": 0, "missing": 0})
    for r in rows:
        c = calls[(r["scenario_id"], r["call"])]
        c["turns"] += 1
        tok = r.get("_tokens")
        if not tok:
            c["missing"] += 1
            continue
        c["input"] += int(tok.get("input") or 0)
        c["output"] += int(tok.get("output") or 0)
    return dict(calls)


def _pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))] if s else 0.0


def summarize(rows: list[dict], price_in: float, price_out: float, overhead: float = 0.0) -> dict:
    """Totals and per-call cost in USD; prices are per 1M tokens, `overhead` a fraction added on top."""
    calls = per_call(rows)
    costs = [(c["input"] * price_in + c["output"] * price_out) / 1e6 * (1 + overhead) for c in calls.values()]
    turns = sum(c["turns"] for c in calls.values())
    tin = sum(c["input"] for c in calls.values())
    tout = sum(c["output"] for c in calls.values())
    n = len(calls)
    return {
        "calls": n, "turns": turns, "turns_without_tokens": sum(c["missing"] for c in calls.values()),
        "input_tokens": tin, "output_tokens": tout,
        "input_per_turn": round(tin / turns) if turns else 0, "output_per_turn": round(tout / turns) if turns else 0,
        "turns_per_call": round(turns / n, 1) if n else 0,
        "usd_total": round(sum(costs), 4),
        "usd_per_call_mean": round(sum(costs) / n, 5) if n else 0,
        "usd_per_call_p50": round(_pct(costs, 0.5), 5), "usd_per_call_p95": round(_pct(costs, 0.95), 5),
        "usd_per_1000_calls": round(sum(costs) / n * 1000, 2) if n else 0,
        "vnd_note": "convert with the exchange rate of the report date",
        "price_in": price_in, "price_out": price_out, "overhead": overhead,
    }


def markdown(s: dict, trace: str) -> str:
    return "\n".join([
        f"Chi phí LLM của agent theo `{trace}` (giá USD / 1M token: vào {s['price_in']}, ra {s['price_out']};"
        f" overhead {s['overhead']:.0%}).",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Cuộc gọi / lượt | {s['calls']} / {s['turns']} |",
        f"| Lượt mỗi cuộc | {s['turns_per_call']} |",
        f"| Token vào / ra mỗi lượt | {s['input_per_turn']} / {s['output_per_turn']} |",
        f"| Chi phí mỗi cuộc, trung bình | {s['usd_per_call_mean']} USD |",
        f"| Chi phí mỗi cuộc, p50 / p95 | {s['usd_per_call_p50']} / {s['usd_per_call_p95']} USD |",
        f"| Chi phí 1.000 cuộc | {s['usd_per_1000_calls']} USD |",
        f"| Lượt không có số token | {s['turns_without_tokens']} |",
        "",
        "Chỉ tính model agent. Bước trích xuất theo lượt và tổng hợp cuối cuộc không có trong trace nên chưa tính;"
        " không trừ giảm giá cache.",
    ])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("trace")
    p.add_argument("--price-in", type=float, default=0.40, help="USD per 1M input tokens")
    p.add_argument("--price-out", type=float, default=1.60, help="USD per 1M output tokens")
    p.add_argument("--overhead", type=float, default=0.0, help="share added for calls not in the trace (0.3 = +30%%)")
    p.add_argument("--md", help="write the markdown table here")
    a = p.parse_args()
    rows = [json.loads(line) for line in Path(a.trace).read_text(encoding="utf-8").splitlines() if line.strip()]
    s = summarize(rows, a.price_in, a.price_out, a.overhead)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    if a.md:
        Path(a.md).write_text(markdown(s, a.trace) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
