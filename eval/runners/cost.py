"""Cost per call from a trace (criterion 7: estimated cost per call).

Reads `_tokens` of each trace row and sums per call (scenario_id + call):
- `_tokens.by_role` (traces from 2026-11-18): every LLM call metered by `CallAgent.usage`: agent (with dropped
  drafts and regenerations), identity decider, per-turn observer, end-of-call extractor; `cached` input tokens
  are priced at `--price-cached`.
- older traces: only `_tokens.input` / `output` of the agent's kept messages, a lower bound; `--overhead` adds a
  share for the missing roles when known.
Not counted: the Jev judge API (`HARNESS_JUDGE`, priced per request, not per token), embeddings / RAG (local), ASR.

    python -m eval.runners.cost eval/runs/<run>/full.jsonl [--price-in 0.40 --price-out 1.60 --price-cached 0.10]
        [--role-price observer=0.10,0.40] [--md out.md]

Default prices: OpenAI gpt-4.1-mini, USD per 1M tokens (input 0.40, output 1.60;
https://developers.openai.com/api/docs/models/gpt-4.1-mini, read 2026-11-12). `--price-cached` defaults to the
input price (no cache discount) unless given.
"""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

ROLES = ("agent", "decider", "observer", "extractor", "other")
Prices = dict[str, tuple[float, float, float]]  # role → (input, output, cached) USD per 1M tokens


def _blank() -> dict:
    return {"input": 0, "output": 0, "cached": 0, "calls": 0}


def per_call(rows: list[dict]) -> dict[tuple[str, str], dict]:
    """(scenario_id, call) → {"turns", "missing", "metered", "roles": {role: {"input", "output", "cached", "calls"}}}.

    `missing` = turns without `_tokens`; `metered` = turns with `by_role` (all roles counted)."""
    calls: dict = defaultdict(lambda: {"turns": 0, "missing": 0, "metered": 0, "roles": defaultdict(_blank)})
    for r in rows:
        c = calls[(r["scenario_id"], r["call"])]
        c["turns"] += 1
        tok = r.get("_tokens")
        if not tok:
            c["missing"] += 1
            continue
        if tok.get("by_role"):
            c["metered"] += 1
            for role, u in tok["by_role"].items():
                for k in ("input", "output", "cached", "calls"):
                    c["roles"][role][k] += int(u.get(k) or 0)
        else:
            a = c["roles"]["agent"]
            a["input"] += int(tok.get("input") or 0)
            a["output"] += int(tok.get("output") or 0)
    return dict(calls)


def usd(u: dict, price: tuple[float, float, float]) -> float:
    p_in, p_out, p_cached = price
    cached = min(u.get("cached", 0), u["input"])
    return ((u["input"] - cached) * p_in + cached * p_cached + u["output"] * p_out) / 1e6


def _pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, max(0, math.ceil(q * len(s)) - 1))] if s else 0.0


def summarize(rows: list[dict], prices: Prices, default: tuple[float, float, float], overhead: float = 0.0) -> dict:
    """Totals, per-role split and per-call cost in USD; `overhead` a fraction added on top (older traces)."""
    calls = per_call(rows)
    price = lambda role: prices.get(role, default)  # noqa: E731
    costs = [sum(usd(u, price(role)) for role, u in c["roles"].items()) * (1 + overhead) for c in calls.values()]
    roles: dict[str, dict] = defaultdict(_blank)
    for c in calls.values():
        for role, u in c["roles"].items():
            for k in u:
                roles[role][k] += u[k]
    turns = sum(c["turns"] for c in calls.values())
    n = len(calls)
    split = {role: {**u, "usd": round(usd(u, price(role)), 4)} for role, u in sorted(roles.items(),
                                                                                   key=lambda kv: ROLES.index(kv[0]) if kv[0] in ROLES else 99)}
    agent = roles.get("agent") or _blank()
    return {
        "calls": n, "turns": turns, "turns_without_tokens": sum(c["missing"] for c in calls.values()),
        "turns_all_roles": sum(c["metered"] for c in calls.values()),
        "input_tokens": sum(u["input"] for u in roles.values()), "output_tokens": sum(u["output"] for u in roles.values()),
        "cached_tokens": sum(u["cached"] for u in roles.values()),
        "agent_input_per_turn": round(agent["input"] / turns) if turns else 0,
        "agent_output_per_turn": round(agent["output"] / turns) if turns else 0,
        "turns_per_call": round(turns / n, 1) if n else 0,
        "by_role": split,
        "usd_total": round(sum(costs), 4),
        "usd_per_call_mean": round(sum(costs) / n, 5) if n else 0,
        "usd_per_call_p50": round(_pct(costs, 0.5), 5), "usd_per_call_p95": round(_pct(costs, 0.95), 5),
        "usd_per_1000_calls": round(sum(costs) / n * 1000, 2) if n else 0,
        "vnd_note": "convert with the exchange rate of the report date",
        "price_default": list(default), "price_by_role": {r: list(p) for r, p in prices.items()}, "overhead": overhead,
    }


def markdown(s: dict, trace: str) -> str:
    d = s["price_default"]
    full = s["turns_all_roles"] == s["turns"] and s["turns"]
    lines = [
        f"Chi phí LLM theo `{trace}` (giá USD / 1M token mặc định: vào {d[0]}, ra {d[1]}, cache {d[2]};"
        f" giá riêng theo vai trò: {s['price_by_role'] or 'không'}; overhead {s['overhead']:.0%}).",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Cuộc gọi / lượt | {s['calls']} / {s['turns']} |",
        f"| Lượt mỗi cuộc | {s['turns_per_call']} |",
        f"| Token agent vào / ra mỗi lượt | {s['agent_input_per_turn']} / {s['agent_output_per_turn']} |",
        f"| Chi phí mỗi cuộc, trung bình | {s['usd_per_call_mean']} USD |",
        f"| Chi phí mỗi cuộc, p50 / p95 | {s['usd_per_call_p50']} / {s['usd_per_call_p95']} USD |",
        f"| Chi phí 1.000 cuộc | {s['usd_per_1000_calls']} USD |",
        f"| Lượt không có số token | {s['turns_without_tokens']} |",
        "",
        "| Vai trò | Lần gọi | Token vào (cache) | Token ra | USD cả run |",
        "|---|---|---|---|---|",
        *[f"| {r} | {u['calls'] or '—'} | {u['input']} ({u['cached']}) | {u['output']} | {u['usd']} |"
          for r, u in s["by_role"].items()],
        "",
        ("Đo mọi lần gọi LLM: agent (cả bản nháp bị bỏ và lần sinh lại), decider, observer, extractor;"
         " vai trò không có dòng là không chạy trong run này."
         if full else
         "Trace cũ: chỉ có token agent của các tin nhắn được giữ lại, nên đây là cận dưới."),
        "Không tính: Jev judge (tính tiền theo request), embedding / RAG và ASR chạy local.",
    ]
    return "\n".join(lines)


def _role_price(text: str) -> tuple[str, tuple[float, float, float]]:
    role, _, nums = text.partition("=")
    parts = [float(x) for x in nums.split(",")]
    if role not in ROLES or len(parts) not in (2, 3):
        raise argparse.ArgumentTypeError(f"--role-price {text!r}: expected ROLE=IN,OUT[,CACHED], ROLE in {ROLES}")
    return role, (parts[0], parts[1], parts[2] if len(parts) == 3 else parts[0])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("trace")
    p.add_argument("--price-in", type=float, default=0.40, help="USD per 1M input tokens")
    p.add_argument("--price-out", type=float, default=1.60, help="USD per 1M output tokens")
    p.add_argument("--price-cached", type=float, default=None, help="USD per 1M cached input tokens (default: --price-in)")
    p.add_argument("--role-price", type=_role_price, action="append", default=[],
                   help="ROLE=IN,OUT[,CACHED] when a role runs another model (repeatable)")
    p.add_argument("--overhead", type=float, default=0.0, help="share added for calls not in the trace (0.3 = +30%%)")
    p.add_argument("--md", help="write the markdown table here")
    a = p.parse_args()
    rows = [json.loads(line) for line in Path(a.trace).read_text(encoding="utf-8").splitlines() if line.strip()]
    default = (a.price_in, a.price_out, a.price_in if a.price_cached is None else a.price_cached)
    s = summarize(rows, dict(a.role_price), default, a.overhead)
    print(json.dumps(s, ensure_ascii=False, indent=1))
    if a.md:
        Path(a.md).write_text(markdown(s, a.trace) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
