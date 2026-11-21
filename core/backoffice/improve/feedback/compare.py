"""Compare two complete synthetic feedback evaluations without claiming improvement."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import sys

from core.backoffice.improve.feedback.__main__ import _publish


def compare(before, after):
    if not all(x.get("comparison_eligible") is True and x.get("official_report") is False for x in (before, after)):
        raise ValueError("Both evaluations must cover the full requested scenario set")
    for field in ("config", "scenario_set_ref", "evaluator_sha256"):
        if not before.get(field) or before.get(field) != after.get(field):
            raise ValueError("Incompatible feedback evaluations")
    if not isinstance(before.get("closing_turn"), bool) or before["closing_turn"] != after.get("closing_turn"):
        raise ValueError("Incompatible closing-turn protocol")
    if not before.get("execution_ref") or before["execution_ref"] == after.get("execution_ref"):
        raise ValueError("Different executions are required")
    metrics = {}
    for name in ("repeat_question_rate", "context_carryover_rate", "task_success_rate", "hallucination_rate",
                 "hallucination_rate_price_promo", "hallucination_rate_price_promo_wrong",
                 "hallucination_rate_price_promo_total", "guardrail_violations"):
        a, b = ((before["metrics"].get(name), after["metrics"].get(name))
                if name.startswith("hallucination_rate_price_promo")
                else (before["metrics"][name], after["metrics"][name]))
        if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)) for v in (a, b)):
            raise ValueError("Invalid metric")
        if name.endswith(("_wrong", "_total")) and any(
            v is not None and (not isinstance(v, int) or v < 0) for v in (a, b)
        ):
            raise ValueError("Invalid metric")
        metrics[name] = {"before": a, "after": b, "delta": None if a is None or b is None else b - a,
                         "unit": "count" if name == "guardrail_violations" or name.endswith(("_wrong", "_total")) else "percentage_points"}
    return {"schema_version": 1, "config": before["config"], "scenario_set_ref": before["scenario_set_ref"],
            "evaluator_sha256": before["evaluator_sha256"], "closing_turn": before["closing_turn"],
            "before": {"run_ref": before["run_ref"], "execution_ref": before["execution_ref"], "coverage": before["coverage"]},
            "after": {"run_ref": after["run_ref"], "execution_ref": after["execution_ref"], "coverage": after["coverage"]},
            "metrics": metrics, "official_report": False,
            "limitations": "No approval, equal model/RAG settings, causal attribution or improvement is verified."}


def main():
    parser = argparse.ArgumentParser(description="Compare two synthetic feedback evaluations of the same scenario set.")
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--synthetic-authorized", action="store_true")
    args = parser.parse_args()
    try:
        if not args.synthetic_authorized:
            raise ValueError("Synthetic authorization required")
        before = json.loads(Path(args.before).read_text(encoding="utf-8"))
        after = json.loads(Path(args.after).read_text(encoding="utf-8"))
        result = compare(before, after)
        _publish(args.out, result)
        for name, values in result["metrics"].items():
            print(f"{name}: {values['before']} -> {values['after']}; delta={values['delta']} {values['unit']}")
    except Exception:
        print("Feedback comparison failed.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
