"""Human labels for the observer: build a worksheet from an agreement report, then score the observers against it.

    observer_worksheet.py make  TRACE.jsonl AGREEMENT.json --out eval/labels/observer_sample.json [--n 40]
    observer_worksheet.py score eval/labels/observer_sample.json

`make` picks ~40 turns where the observers' labels are most informative (model-added claims, `facts_used` or question
slots that differ, then turns with policy numbers in the reply, then the rest at random with a fixed seed) and writes,
per turn, what the customer and the agent said, the tool results, the slots the agent already knew, what each observer
extracted, and an empty `human` block.

The labeler fills `human` with the COMPLETE correct sets for the turn, reading only customer / agent / tools / known:
- `claims`: checkable facts the agent stated, as [field, value] (BTC fields: price_vnd, promo_*_active, in_stock, freeship,
  delivery_days, return_days, warranty_months, ...). A figure the schema has no field for (pickup days) goes in `unmapped`.
- `facts_used`: slots from `known` the reply actually used; `questions`: slots the agent asked about.
Set `"done": true` when a turn is labelled. `score` then gives each observer's precision and recall per label type.
A labeller must not see the observers' answers first: they are under `observers`; hide that key while labelling.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.agent.observe import MODEL_CLAIMS  # noqa: E402
from eval.runners.observer_agreement import brief_of  # noqa: E402


def short(result) -> dict:
    keep = ("sku", "final_price_vnd", "list_price_vnd", "in_stock", "qty", "restock_expected", "applied_promos", "refund_days",
            "fee_vnd", "extra_payment_vnd", "estimated_delivery", "order_id", "status", "error", "callback_at", "ticket_id")
    if not isinstance(result, dict):
        return {}
    out = {k: result[k] for k in keep if k in result}
    if "applied_promos" in out:
        out["applied_promos"] = [a.get("promo_code") for a in out["applied_promos"]]
    if "items" in result:
        out["items"] = [{"sku": i.get("sku"), "list_price_vnd": i.get("list_price_vnd")} for i in result["items"][:4]]
    return out


def make(trace: Path, agreement: Path, out: Path, n: int) -> None:
    rows = {f"{r['scenario_id']}|{r['call']}|{r['turn']}": r for r in map(json.loads, trace.read_text(encoding="utf-8").splitlines()) if r}
    ex = json.loads(agreement.read_text(encoding="utf-8"))["extractions"]
    names = [k for k in ex if k != "rules"]
    keys = [k for k in rows if all(k in ex[nm] for nm in names)]

    def differs(k):
        a, b = (ex[nm][k] for nm in names[:2])
        return (a["facts_used"] != b["facts_used"]) + (a["questions"] != b["questions"]) + \
               (a["claims"] != b["claims"]) * 2 + any(c[0] in MODEL_CLAIMS for c in a["claims"] + b["claims"])

    def numbers(k):
        return any(w in rows[k]["agent_text"] for w in ("ngày", "tháng", "phí"))

    rng = random.Random(7)
    ordered = sorted(keys, key=lambda k: (-differs(k), not numbers(k), rng.random()))
    chosen = ordered[:n]
    brief_of_call = {}  # the trace keeps the Call Brief at turn 1 of a call only: later turns use it too
    for k, r in rows.items():
        if r.get("_brief"):
            brief_of_call[tuple(k.split("|")[:2])] = r
    sheet = []
    for k in sorted(chosen):
        r = rows[k]
        first = brief_of_call.get(tuple(k.split("|")[:2]), r)
        sheet.append({
            "id": k, "customer": r.get("_customer_text_norm") or r["customer_text"], "agent": r["agent_text"],
            "tools": [{"name": c["name"], "result": short(c.get("result"))} for c in r.get("tool_calls") or []],
            "known": sorted(set((brief_of(first) or {}).get("profile_facts", {})) | set((first.get("_brief") or {}).get("must_not_ask") or [])),
            "observers": {nm: {k2: ex[nm][k][k2] for k2 in ("claims", "questions", "facts_used")} for nm in names},
            "human": {"done": False, "claims": [], "unmapped": [], "facts_used": [], "questions": []}})
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"observers": names, "turns": sheet}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ {out}: {len(sheet)} lượt cần gắn nhãn (điền khối `human`, ẩn khối `observers` khi gắn).")


def score(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    done = [t for t in data["turns"] if t["human"].get("done")]
    if not done:
        print("Chưa lượt nào có human.done = true.")
        return
    print(f"{len(done)}/{len(data['turns'])} lượt đã gắn nhãn")
    for nm in data["observers"]:
        for label in ("claims", "facts_used", "questions"):
            tp = fp = fn = 0
            for t in done:
                got = {json.dumps(x) for x in t["observers"][nm][label]}
                want = {json.dumps(x) for x in t["human"][label]}
                tp, fp, fn = tp + len(got & want), fp + len(got - want), fn + len(want - got)
            p = tp / (tp + fp) if tp + fp else float("nan")
            r = tp / (tp + fn) if tp + fn else float("nan")
            print(f"  {nm:<28} {label:<11} precision {p:.2f}  recall {r:.2f}   (đúng {tp}, thừa {fp}, thiếu {fn})")
    miss = [t for t in done if t["human"].get("unmapped")]
    print(f"  claim không có trường trong schema (ngoài BTC): {sum(len(t['human']['unmapped']) for t in miss)} ở {len(miss)} lượt")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("trace", type=Path)
    m.add_argument("agreement", type=Path)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--n", type=int, default=40)
    s = sub.add_parser("score")
    s.add_argument("sheet", type=Path)
    args = ap.parse_args()
    make(args.trace, args.agreement, args.out, args.n) if args.cmd == "make" else score(args.sheet)


if __name__ == "__main__":
    main()
