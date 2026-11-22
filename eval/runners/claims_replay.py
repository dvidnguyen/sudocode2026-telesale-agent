"""Re-extract the rule-based claims of a trace with the current `observe.py` and with an older copy, and score both.

    python -m eval.runners.claims_replay --scenarios eval/testsets/public --trace eval/runs/<run>/full.jsonl \
        --old path/to/observe_before.py [--show-changes]

Why: changing the instrument (docs/eval/eval-protocol.md §3) must not change the agent's trace. Each trace turn is
rebuilt from what the trace keeps (customer text, tool calls and results, the reply) and the SAME text goes through
both versions, so every difference is the instrument's. Rule claims only (price, promo, stock, freeship, return /
delivery days, warranty, fee): no model call, no cost, deterministic. Claims a model adds (`MODEL_CLAIMS`) are left
out of both sides. Scored like BTC's `hallucination_rate` (`eval/runners/claims_report.py`).
"""
from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "BTC-Data-Vong1-TEAMS" / "eval"))

from langchain_core.messages import BaseMessage  # noqa: E402

from eval.runners.claims_report import is_price_promo  # noqa: E402
from eval.runners.observer_agreement import brief_of, calls_of, turn_of  # noqa: E402


def load_observe(path: Path | None):
    """The current `core.agent.observe`, or a copy of an older version loaded from `path`."""
    if path is None:
        from core.agent import observe
        return observe
    spec = importlib.util.spec_from_file_location(f"observe_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # @dataclass looks the module up by name
    spec.loader.exec_module(mod)
    return mod


def _named(brief: dict | None) -> dict | None:
    """The trace keeps only the SKUs of the Call Brief's products: add the catalog names the live brief carries."""
    if not brief:
        return brief
    from core.memory import variants

    for p in brief.get("products_advised") or []:
        p.setdefault("name", variants.product_name(p.get("sku")))
    return brief


def rule_claims(observe, rows: list[dict]) -> dict[tuple, list[dict]]:
    """{(scenario, call, turn): claims} from the rules alone."""
    out: dict[tuple, list[dict]] = {}
    for (sid, call), turns in calls_of(rows).items():
        history: list[BaseMessage] = []
        brief = None
        for row in turns:
            brief = _named(brief_of(row)) or brief
            turn = turn_of(row)
            history += turn
            focus = observe.focus_sku_of(history, brief)
            products = observe.call_products(history, brief)
            out[(sid, call, row["turn"])] = observe.rules_note(len(history), turn, brief, focus, products).claims
    return out


def score(scenarios: dict, claims: dict[tuple, list[dict]]) -> dict:
    total = wrong = price_total = price_wrong = 0
    wrong_rows = []
    for (sid, call, turn), cs in sorted(claims.items()):
        gt = ((scenarios.get(sid) or {}).get("calls") or {}).get(call, {}).get("ground_truth_facts", {})
        for c in cs:
            if c["field"] not in gt:
                continue
            bad = c["value"] != gt[c["field"]]
            total += 1
            wrong += bad
            if is_price_promo(c["field"]):
                price_total += 1
                price_wrong += bad
            if bad:
                wrong_rows.append((sid, call, turn, c["field"], c["value"], gt[c["field"]]))
    return {"scored": total, "wrong": wrong, "price_promo_scored": price_total, "price_promo_wrong": price_wrong,
            "wrong_rows": wrong_rows}


def main(argv: list[str] | None = None) -> int:
    import reference_eval as ref

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--trace", type=Path, required=True)
    ap.add_argument("--old", type=Path, required=True, help="older copy of core/agent/observe.py")
    ap.add_argument("--show-changes", action="store_true", help="list every claim that differs")
    args = ap.parse_args(argv)
    scenarios = ref.load_scenarios(str(args.scenarios))
    rows = [r for turns in ref.load_trace(str(args.trace)).values() for r in turns]
    old, new = load_observe(args.old), load_observe(None)
    c_old, c_new = rule_claims(old, rows), rule_claims(new, rows)
    s_old, s_new = score(scenarios, c_old), score(scenarios, c_new)
    print(f"trace {args.trace} · {len(c_new)} turns · rule claims only")
    for name, s in (("before", s_old), ("after ", s_new)):
        print(f"{name}  scored {s['scored']:4}  wrong {s['wrong']:3}  price/promo {s['price_promo_wrong']}/{s['price_promo_scored']}")
    gone = sorted(set(s_old["wrong_rows"]) - set(s_new["wrong_rows"]))
    new_wrong = sorted(set(s_new["wrong_rows"]) - set(s_old["wrong_rows"]))
    print(f"\nwrong before, not after ({len(gone)}):")
    for r in gone:
        print("  ", *r)
    print(f"wrong after, not before ({len(new_wrong)}):")
    for r in new_wrong:
        print("  ", *r)
    if args.show_changes:
        print("\nclaims that differ (turn: before → after):")
        for k in sorted(c_new):
            a = sorted((c["field"], str(c["value"])) for c in c_old.get(k, []))
            b = sorted((c["field"], str(c["value"])) for c in c_new[k])
            if a != b:
                print(f"  {k}: -{sorted(set(a) - set(b))} +{sorted(set(b) - set(a))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
