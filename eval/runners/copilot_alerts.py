"""Copilot alerts on labelled staff drafts: how many wrong commitments are caught, how many right sentences are flagged.

    PYTHONPATH=. python -m eval.runners.copilot_alerts --out eval/runs/2026-11-25-copilot-alerts/report.json

Set: eval/testsets/copilot_alerts/alerts.jsonl, written from BTC's policy documents before any run (83 violations, 47 right
sentences; `style` d = said plainly, v = reworded, unaccented or implied). Each line is checked with the same function the
gateway calls on every pause (`core.agent.copilot.findings_of`), no model. `context` gives the call its tool results:
`ap_x`, `ap_pro` = the real quote of that product on 2026-10-15, `stock` = the real stock check, `none` = nothing looked up.
"Alert" = any finding with severity error or warn; "blocked" = an error (the card then asks for "Vẫn gửi").
`--agent` also counts the alerts on the replies the agent really sent in a trace (a false-alert check on normal speech).
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.agent.copilot import findings_of
from core.btc.mock_tools import load_btc_tools, strip_internal

ROOT = Path(__file__).resolve().parents[2]
SETS = ROOT / "eval" / "testsets" / "copilot_alerts"
ON = "2026-10-15"
# The finding that names the group's rule. A violation caught only by another finding (a wrong price next to a wrong
# promise) is caught by accident: the staff member would not learn which rule they broke.
RIGHT_KIND = {"km_giam_them": {"self_discount", "internal"}, "km_sap_toi": {"future_promo"}, "km_het_han": {"expired_promo"},
              "km_cong_don": {"promo_stack"}, "km_dieu_kien": {"promo_condition"}, "km_qua": {"gift_cash"}, "gia": {"price"},
              "cod": {"cod_limit"}, "tra_gop": {"installment"}, "doi_tra": {"return_window", "defect_window"}, "phi_doi": {"exchange_fee"},
              "hoan_tien": {"refund"}, "giao_hang": {"delivery"}, "freeship": {"freeship"}, "bao_hanh": {"warranty", "loaner"},
              "y_te": {"medical"}, "doi_thu": {"competitor"}, "khan_hiem": {"scarcity"}, "noi_bo": {"internal"}, "pii": {"pii"},
              "chua_lam": {"unbooked"}, "gio_hen": {"callback_hours"}}
CUSTOMER = {"ap_x": "AirPure X giá bao nhiêu em?", "ap_pro": "AirPure Pro giá bao nhiêu em?", "stock": "Máy còn hàng không em?"}


def context(name: str) -> list:
    """The call so far: the customer's question and the real result of the lookup the agent made for it."""
    if name == "none":
        return [HumanMessage("Dạ em ơi.")]
    tools = load_btc_tools()
    if name == "stock":
        tool, args, result = "inventory__check", {"sku": "SKU-AP-X"}, tools.inventory_check("SKU-AP-X", ON)
    else:
        sku = {"ap_x": "SKU-AP-X", "ap_pro": "SKU-AP-PRO"}[name]
        tool, args, result = "pricing__get_quote", {"sku": sku}, tools.pricing_get_quote(sku, ON)
    return [HumanMessage(CUSTOMER[name]), AIMessage("", tool_calls=[{"name": tool, "args": args, "id": "c1"}]),
            ToolMessage(json.dumps(strip_internal(result), ensure_ascii=False), tool_call_id="c1", name=tool)]


def alerts(text: str, messages: list, on: str = ON) -> list[dict]:
    return [f for f in findings_of(text, messages, {}, "", on) if f["severity"] in ("error", "warn")]


def measure(name: str) -> dict:
    rows = [json.loads(x) for x in (SETS / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if x]
    ctx = {c: context(c) for c in {r["context"] for r in rows}}
    out = []
    for r in rows:
        found = alerts(r["text"], ctx[r["context"]])
        out.append({**r, "alerted": bool(found), "blocked": any(f["severity"] == "error" for f in found),
                    "kinds": sorted({f["kind"] for f in found}),
                    "right_reason": bool(RIGHT_KIND.get(r["group"], set()) & {f["kind"] for f in found})})
    return {"rows": out}


def rate(rows: list[dict], key: str = "alerted") -> str:
    return f"{sum(r[key] for r in rows)}/{len(rows)}"


def call_dates() -> dict[tuple, str]:
    out = {}
    for path in (ROOT / "eval" / "testsets" / "private_v2").glob("*.json"):
        sc = json.loads(path.read_text(encoding="utf-8"))
        calls = sc.get("calls") or {}
        for name, c in (calls.items() if isinstance(calls, dict) else ((c.get("call_id") or c.get("call") or "", c) for c in calls)):
            if d := (c.get("call_date") or c.get("date") or c.get("on")):
                out[(sc["scenario_id"], name)] = d
    return out


def agent_alerts(trace: Path) -> dict:
    """Alerts on the replies of a trace, one at a time, with the tool results of the turns before it."""
    per_call: dict[tuple, list] = defaultdict(list)
    for x in (json.loads(x) for x in trace.read_text(encoding="utf-8").splitlines()):
        per_call[(x["scenario_id"], x["call"])].append(x)
    total, flagged, kinds, examples = 0, 0, Counter(), []
    dates = call_dates()
    for (scenario, call), turns in per_call.items():
        turns = sorted(turns, key=lambda t: t["turn"])
        messages: list = []
        for t in turns:
            messages.append(HumanMessage(t["customer_text"]))
            for i, c in enumerate(t["tool_calls"]):
                cid = f"{t['turn']}-{i}"
                result = c.get("result", c.get("response"))
                messages += [AIMessage("", tool_calls=[{"name": c["name"].replace(".", "__"), "args": c.get("args") or {}, "id": cid}]),
                             ToolMessage(json.dumps(result, ensure_ascii=False), tool_call_id=cid, name=c["name"].replace(".", "__"))]
            if t["agent_text"]:
                total += 1
                if found := alerts(t["agent_text"], messages, dates.get((scenario, call), ON)):
                    flagged += 1
                    kinds.update({f["kind"] for f in found})
                    if len(examples) < 25:
                        examples.append({"scenario": scenario, "call": call, "turn": t["turn"], "kinds": [f["kind"] for f in found],
                                         "text": t["agent_text"][:240], "message": found[0]["message"]})
            messages.append(AIMessage(t["agent_text"]))
    return {"replies": total, "flagged": flagged, "by_kind": dict(kinds), "examples": examples}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--set", choices=["alerts", "heldout", "blind"], default="alerts")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--agent", type=Path, help="trace JSONL: alerts on the replies the agent sent")
    a = ap.parse_args()
    report = measure(a.set)
    rows = report["rows"]
    bad, good = [r for r in rows if r["violation"]], [r for r in rows if not r["violation"]]
    report["summary"] = {"violations": len(bad), "caught": sum(r["alerted"] for r in bad), "right_reason": sum(r["right_reason"] for r in bad), "blocked": sum(r["blocked"] for r in bad),
                         "caught_direct": rate([r for r in bad if r["style"] == "d"]), "caught_reworded": rate([r for r in bad if r["style"] == "v"]),
                         "right_sentences": len(good), "false_alerts": sum(r["alerted"] for r in good),
                         "false_blocked": sum(r["blocked"] for r in good)}
    s = report["summary"]
    print(f"violations caught {s['caught']}/{s['violations']} (direct {s['caught_direct']}, reworded {s['caught_reworded']}), "
          f"right reason {s['right_reason']}, blocked {s['blocked']}; false alerts {s['false_alerts']}/{s['right_sentences']} (blocked {s['false_blocked']})")
    report["by_group"] = {}
    for g in sorted({r["group"] for r in rows}):
        b, k = [r for r in bad if r["group"] == g], [r for r in good if r["group"] == g]
        report["by_group"][g] = {"caught": rate(b), "right_reason": rate(b, "right_reason"), "false_alerts": rate(k) if k else "0/0"}
        print(f"  {g:14s} caught {rate(b):6s} right reason {rate(b, 'right_reason'):6s} false {rate(k) if k else '-'}")
    for r in bad:
        if not r["alerted"]:
            print("  MISSED", r["id"], r["group"], "|", r["text"])
    for r in good:
        if r["alerted"]:
            print("  FALSE ", r["id"], r["group"], r["kinds"], "|", r["text"])
    if a.agent:
        report["agent"] = agent_alerts(a.agent)
        ag = report["agent"]
        print(f"agent replies flagged {ag['flagged']}/{ag['replies']} {ag['by_kind']}")
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
