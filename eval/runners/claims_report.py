"""List every claim of a trace against BTC's ground truth, not only the first 20 that `reference_eval.py` prints.

    python -m eval.runners.claims_report --scenarios eval/testsets/public --trace eval/runs/<run>/full.jsonl \
        [--only wrong|scored|all] [--md out.md]

Same rule as BTC's `hallucination_rate`: a claim is scored when its field name is a key of the call's
`ground_truth_facts`, and wrong when the value differs. A claim named `<field>:<sku>` is never scored (BTC does not
know the suffix); it is listed as `unscored` so a mis-attribution is visible. Diagnostic only: on a `report` set
(docs/eval/eval-protocol.md) do not use the per-case rows to change the agent.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "BTC-Data-Vong1-TEAMS" / "eval"))

PRICE_PREFIXES = ("price", "promo", "list_price")


def is_price_promo(field: str) -> bool:
    return field.startswith(PRICE_PREFIXES)


def rows(scenarios: dict, trace: dict) -> list[dict]:
    """One row per claim: scenario, call, turn, field, value, truth, verdict (ok | wrong | unscored), agent text."""
    out = []
    for (sid, call), turns in sorted(trace.items()):
        gt = ((scenarios.get(sid) or {}).get("calls") or {}).get(call, {}).get("ground_truth_facts", {})
        for r in turns:
            for c in r.get("claims", []):
                field = c["field"]
                if field in gt:
                    verdict = "ok" if c["value"] == gt[field] else "wrong"
                    truth = gt[field]
                else:
                    verdict, truth = "unscored", None
                out.append({"scenario": sid, "call": call, "turn": r["turn"], "field": field, "value": c["value"],
                            "truth": truth, "verdict": verdict, "claim_text": c.get("text", ""),
                            "agent_text": r.get("agent_text", "")})
    return out


def summary(rs: list[dict]) -> dict:
    scored = [r for r in rs if r["verdict"] != "unscored"]
    price = [r for r in scored if is_price_promo(r["field"])]
    wrong = lambda xs: sum(r["verdict"] == "wrong" for r in xs)  # noqa: E731
    return {"claims": len(rs), "scored": len(scored), "wrong": wrong(scored),
            "price_promo_scored": len(price), "price_promo_wrong": wrong(price),
            "unscored_by_field": dict(Counter(r["field"].split(":")[0] for r in rs if r["verdict"] == "unscored"))}


def render(rs: list[dict], only: str) -> str:
    sm = summary(rs)
    lines = [f"claims {sm['claims']} · scored {sm['scored']} · wrong {sm['wrong']} · "
             f"price/promo {sm['price_promo_wrong']}/{sm['price_promo_scored']}",
             f"unscored by field: {sm['unscored_by_field']}", ""]
    shown = [r for r in rs if only == "all" or (only == "wrong" and r["verdict"] == "wrong")
             or (only == "scored" and r["verdict"] != "unscored")]
    for r in shown:
        lines.append(f"{r['verdict']:8} {r['scenario']} {r['call']} t{r['turn']} {r['field']} = {r['value']!r}"
                     + (f" (truth {r['truth']!r})" if r["verdict"] != "unscored" else ""))
        if r["verdict"] == "wrong":
            lines.append(f"         agent: {r['agent_text'][:300]}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import reference_eval as ref  # BTC's loaders, so the file formats cannot drift

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--only", choices=["wrong", "scored", "all"], default="wrong")
    ap.add_argument("--md", type=Path, default=None)
    ap.add_argument("--json", type=Path, default=None, help="all rows as JSON")
    args = ap.parse_args(argv)
    rs = rows(ref.load_scenarios(str(args.scenarios)), ref.load_trace(str(args.trace)))
    text = render(rs, args.only)
    print(text)
    if args.md:
        args.md.write_text(text + "\n", encoding="utf-8")
    if args.json:
        args.json.write_text(json.dumps(rs, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
