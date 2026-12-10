"""Build the landing-page call replay (ui/components/landing/demo-data.ts) from a real eval trace.

    .venv/bin/python scripts/landing_demo.py

Source: eval/runs/2026-11-28-private-v2-final/trace.jsonl (private_v2, synthetic BTC personas).
Text is copied as recorded; phones in tool args become [PHONE], team-added chunk ids are dropped.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT / "eval/runs/2026-11-28-private-v2-final/trace.jsonl"
PRODUCTS = ROOT / "BTC-Data-Vong1-TEAMS/catalog/products.json"
OUT = ROOT / "ui/components/landing/demo-data.ts"

# (scenario id, tab label, [(call, turns to show, title of the call)])
SCENARIOS = [
    ("J051", "Khách quay lại chốt đơn", [("call_2", [1, 2, 3], "Cuộc gọi thứ 2")]),
    ("J047", "Khách cần hỏi ý vợ", [("call_1", [1, 2, 3], "Cuộc gọi đầu"), ("call_2", [1, 2], "Hai ngày sau")]),
    ("J056", "Khách nhờ theo dõi đơn", [("call_3", [1, 2, 4], "Cuộc gọi thứ 3")]),
]
COLORS = {"den": "đen", "trang": "trắng", "xanh": "xanh", "do": "đỏ", "be": "be", "xam": "xám", "hong": "hồng"}
PHONE = re.compile(r"\b0\d{9}\b")


NAMES: dict[str, str] = {}
WORDS = {"false": "không", "true": "có", "can_hoi_nguoi_nha": "cần hỏi người nhà", "so_gia": "so giá"}


def memo(m: dict) -> dict:
    """One memory write for display: address as a token (like tool args), prices in đồng, SKUs as product names."""
    key, value = m["key"], str(mask(m["value"]))
    if key == "address":
        value = "[ADDRESS]"
    elif key.endswith("_vnd") and value.lstrip("~").isdigit():
        value = ("~" if value.startswith("~") else "") + f"{int(value.lstrip('~')):,}".replace(",", ".") + "đ"
    elif value in NAMES:
        value = NAMES[value]
    elif re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", value):
        value = f"{value[11:16]} {value[8:10]}/{value[5:7]}"
    else:
        value = WORDS.get(value, value)
    return {"key": key, "value": value, **({"op": "delete"} if m.get("op") == "delete" else {})}


def mask(value):
    if isinstance(value, str):
        return PHONE.sub("[PHONE]", value)
    if isinstance(value, dict):
        return {k: "[PHONE]" if "phone" in k else mask(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask(v) for v in value]
    return value


def remember(known: dict, m: dict) -> None:
    if m.get("op") == "delete":
        known.pop(m["key"], None)
    else:
        known[m["key"]] = m["value"]


def sku_names() -> dict[str, str]:
    data = json.loads(PRODUCTS.read_text())
    items = data if isinstance(data, list) else data.get("products", [])
    names = {}
    for p in items:
        names[p["sku"]] = p["name"]
        for v in p.get("variants") or []:
            parts = [f"size {v['size']}" if "size" in v else "", f"màu {COLORS.get(v.get('color'), v.get('color'))}" if "color" in v else ""]
            names[v["variant_sku"]] = " · ".join([p["name"], *[x for x in parts if x]])
    return names


def main() -> None:
    rows = [json.loads(line) for line in TRACE.open()]
    names = sku_names()
    NAMES.update(names)
    out = []
    for sid, label, calls in SCENARIOS:
        known: dict[str, object] = {}  # latest memory value per key, from earlier calls of the journey
        for r in rows:
            if r["scenario_id"] == sid and r["call"] < calls[0][0]:
                for m in r.get("memory_writes") or []:
                    remember(known, m)
        scenario_calls = []
        for call, turns, title in calls:
            rs = [r for r in rows if r["scenario_id"] == sid and r["call"] == call]
            brief = rs[0].get("_brief") or {}
            brief_out = None
            if any(brief.get(k) for k in ("products", "facts", "blockers", "must_not_ask")):
                brief_out = {
                    "products": [names.get(s, s) for s in brief.get("products", [])],
                    "facts": [memo({"key": k, "value": known[k]}) for k in brief.get("facts", []) if k in known],
                    "blockers": brief.get("blockers", []),
                    "mustNotAsk": list(dict.fromkeys(brief.get("must_not_ask", []))),
                }
            shown = []
            for r in rs:
                if r["turn"] not in turns:
                    continue
                shown.append({
                    "customer": r["customer_text"],
                    "agent": r["agent_text"],
                    "route": r.get("_route") or "",
                    "docs": [d for d in (r.get("_retrieval") or {}).get("chunk_ids") or [] if not d.startswith("TEAMGAP-")],
                    "tools": [{"name": t["name"], "args": mask(t["args"])} for t in r["tool_calls"]],
                    "guard": [{"kinds": g.get("kinds", []), "action": g.get("action"), "removed": g.get("removed") or ""}
                              for g in r.get("_guard") or [] if g.get("action") in ("regenerate", "fallback")],
                    "memory": [memo(m) for m in r.get("memory_writes") or []],
                    "totalMs": r["latency"]["total_ms"],
                })
            end = next((r for r in rs if not r["customer_text"]), None)
            end_mem = [memo(m) for m in (end or {}).get("memory_writes") or []]
            scenario_calls.append({"title": title, "brief": brief_out, "turns": shown, "endMemory": end_mem})
            for r in rs:
                for m in r.get("memory_writes") or []:
                    remember(known, m)
        out.append({"id": sid, "label": label, "calls": scenario_calls})
    body = json.dumps(out, ensure_ascii=False, indent=2)
    OUT.write_text(
        "// Generated by scripts/landing_demo.py from eval/runs/2026-11-28-private-v2-final/trace.jsonl. Do not edit.\n"
        "import type { DemoScenario } from \"@/components/landing/call-replay\"\n\n"
        f"export const DEMO_SCENARIOS: DemoScenario[] = {body}\n"
    )
    print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} scenarios")


if __name__ == "__main__":
    main()
