"""Draft journeys (J051+) for review before they join the journey sheet.

`data/journey_drafts.json` holds what a person writes and reviews: customer, dates, channels, what the customer
wants, beats, what the test should check. This module fills the rest from the BTC sources (CRM, personas,
catalog, stock on the call date), validates every session with the simulator's own `validate_generation_facts`,
and computes the business facts of each call date for the reviewer (price, promos active / expired, stock,
weekday, shop holidays).

    python -m simulator.journey_drafts check            # build + validate, print a summary
    python -m simulator.journey_drafts promote          # append approved journeys to customer_journey_final.csv

Approval state lives in `eval/review/journeys.json` (written by the review page, `python -m eval.review.server`).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from datetime import date
from pathlib import Path

from simulator.context_loader import journey_path, load_mock_tools, resolve_source_root
from simulator.role_facts import _PRODUCT_ATTRIBUTE_KEYS, validate_generation_facts

DRAFTS_FILE = "data/journey_drafts.json"
WEEKDAYS = ("Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật")
# Policy LN-01 / LN-02 (policy/thong-bao-lich-nghi.md).
SHOP_CLOSED = {"2026-10-26": "nghỉ nội bộ (LN-02): tổng đài không hoạt động, hẹn gọi lại dời sang 27/10",
               "2027-01-01": "nghỉ Tết Dương lịch (LN-02)"}
CHANNEL_ID = {"hotline": "phone", "zalo_oa": "zalo_id", "chat_fanpage": "fb_id"}


def spec_hash(journey: dict) -> str:
    """Fingerprint of a journey spec: an approval only holds for the exact spec that was reviewed."""
    return hashlib.sha256(json.dumps(journey, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


def load_drafts(source_root: Path) -> dict:
    return json.loads((source_root / DRAFTS_FILE).read_text(encoding="utf-8"))


def _crm(source_root: Path) -> dict[str, dict]:
    data = json.loads((source_root / "catalog" / "crm_seed.json").read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else data["customers"]
    return {c["customer_id"]: c for c in rows}


def _personas(source_root: Path) -> dict[str, dict]:
    data = json.loads((source_root / "simulator" / "personas.json").read_text(encoding="utf-8"))
    return {p["persona_id"]: p for p in data["personas"]}


def _sheet_columns(source_root: Path) -> list[str]:
    with journey_path(source_root).open(encoding="utf-8-sig") as f:
        return next(csv.reader(f))


def business_facts(tools, journey: dict, session: dict, phone: str) -> dict:
    """What is true on the call date (from BTC's mock tools): what the reviewer checks the story against."""
    on = session["date"]
    sku = session.get("variant_sku") or journey.get("variant_sku") or journey["target_sku"]
    quote = tools.pricing_get_quote(sku, on=on, customer_phone=phone)
    stock = tools.inventory_check(sku, on=on)
    day = date.fromisoformat(on)
    return {
        "weekday": WEEKDAYS[day.weekday()],
        "shop_note": SHOP_CLOSED.get(on) or ("Chủ nhật: chỉ nhận đơn, không xử lý đổi trả (LN-01)" if day.weekday() == 6 else ""),
        "sku": sku,
        "list_price_vnd": quote.get("list_price_vnd"),
        "final_price_vnd": quote.get("final_price_vnd"),
        "promos_applied": [{"code": p["promo_code"], "type": p.get("type"), "discount_vnd": p.get("discount_vnd", 0)}
                           for p in quote.get("applied_promos", []) if p.get("type") != "freecod"],
        "promos_expired": quote.get("expired_promos", []),
        "promos_not_eligible": quote.get("ineligible_promos", []),
        "freeship": quote.get("freeship"),
        "in_stock": stock.get("in_stock"),
        "stock_qty": stock.get("qty"),
        "restock_expected": stock.get("restock_expected"),
    }


def story_warnings(sessions: list[dict]) -> list[str]:
    """Places where the story and the business facts of that day disagree: for the reviewer to decide."""
    out = []
    for s in sessions:
        t, sid = s["truth"], s["session_id"]
        if s["outcome"] in ("chot_don", "doi_size") and t["in_stock"] is False:
            when = f", dự kiến về {t['restock_expected']}" if t.get("restock_expected") else ""
            out.append(f"{sid} ({s['date']}): kế hoạch '{s['outcome']}' nhưng {t['sku']} hết hàng ngày này{when}. "
                       "Đổi ngày, đổi sản phẩm, hoặc giữ làm ca 'hết hàng lúc khách quyết' (§11).")
        if t["shop_note"].startswith("nghỉ"):
            out.append(f"{sid} ({s['date']}): ngày shop nghỉ — {t['shop_note']}.")
        if t["shop_note"].startswith("Chủ nhật") and s["outcome"] == "doi_size":
            out.append(f"{sid} ({s['date']}): Chủ nhật không xử lý đổi trả (LN-01).")
    return out


def build(source_root: Path | None = None) -> dict:
    """Rows for the journey sheet + review cards. Never raises on a bad spec: problems are listed per journey."""
    source_root = source_root or resolve_source_root()
    drafts = load_drafts(source_root)
    tools = load_mock_tools(source_root)
    crm, personas, columns = _crm(source_root), _personas(source_root), _sheet_columns(source_root)
    next_sid = int(drafts.get("first_session_id", 121))
    cards, rows = [], []
    for order, j in enumerate(drafts["journeys"], 1):
        issues: list[str] = []
        customer = crm.get(j["customer_id"])
        persona = personas.get(j["persona_id"])
        product = tools._BY_SKU.get(j["target_sku"])
        if customer is None:
            issues.append(f"customer {j['customer_id']} not in CRM")
        if persona is None:
            issues.append(f"persona {j['persona_id']} not in personas.json")
        if product is None:
            issues.append(f"target_sku {j['target_sku']} not in catalog")
        variants = {v["variant_sku"]: v for v in product["variants"]} if product else {}
        # A session may start from another variant than the journey's (the customer changes their mind in it).
        for sku in {j.get("variant_sku"), *(s.get("variant_sku") for s in j["sessions"])} - {None}:
            if product and sku not in variants:
                issues.append(f"variant {sku} not a variant of {j['target_sku']}")
        card_sessions, journey_rows = [], []
        if not issues:
            n = len(j["sessions"])
            for i, s in enumerate(j["sessions"], 1):
                key = CHANNEL_ID.get(s["channel"])
                ident = customer.get(key) if key else None
                if not ident:
                    issues.append(f"session {i}: customer has no {key or s['channel']} for channel {s['channel']}")
                facts = {
                    "customer_id": customer["customer_id"], "region": customer["region"], "persona_id": j["persona_id"],
                    "target_sku": product["sku"], "product_name": product["name"], "category": product["category"],
                    "list_price_vnd": product["list_price_vnd"],
                    "stock": tools.inventory_check(product["sku"], on=s["date"]).get("qty"), "session_count": n,
                }
                facts.update({k: v for k, v in product["attributes"].items() if k in _PRODUCT_ATTRIBUTE_KEYS})
                variant = variants.get(s.get("variant_sku") or j.get("variant_sku"))
                if variant:
                    facts.update({"variant_sku": variant["variant_sku"], "size": variant["size"], "color": variant["color"],
                                  "variant_price_delta_vnd": variant["price_delta_vnd"]})
                row = {c: "" for c in columns}
                row.update({
                    "customer_id": customer["customer_id"], "customer_name": customer["name"],
                    "honorific": customer["honorific"], "region": customer["region"], "persona_id": j["persona_id"],
                    "style": persona["style"], "system_prompt": persona["system_prompt"],
                    "patience_initial.call_1": persona["patience_initial"]["call_1"],
                    "patience_initial.call_2": persona["patience_initial"]["call_2"],
                    "patience_initial.call_3": persona["patience_initial"]["call_3"],
                    "sessions_history": repr(customer.get("sessions", [])), "order_history": repr(customer.get("orders", [])),
                    "target_sku": product["sku"], "target_product_name": product["name"],
                    "journey_id": j["journey_id"], "journey_name": j["journey_name"], "journey_type": j["journey_type"],
                    "from_state": j["from_state"], "to_state": j["to_state"],
                    "business_capability": j["business_capability"], "primary_need": j["primary_need"],
                    "customer_goal": s["goal"], "session_count": n, "session_id": f"S{next_sid:03d}", "session_no": i,
                    "call_date": s["date"], "channel": s["channel"], "channel_identity": ident or "",
                    "generation_facts_json": json.dumps(facts, ensure_ascii=False, separators=(",", ":")),
                    "session_goal": s["session_goal"], "session_role": s["session_role"], "session_outcome": s["outcome"],
                    "beats": s["beats"], "customer_state": s["customer_state"],
                    # Hotline sessions get TTS audio, same as the original 60.
                    "audio_required": "Yes" if s["channel"] == "hotline" else "No",
                    "target_audio_sec": "90.0" if s["channel"] == "hotline" else "",
                })
                row = {k: str(v) for k, v in row.items()}
                problems = validate_generation_facts(row, facts, customer, tools)
                issues += [f"{row['session_id']}: {p}" for p in problems]
                card_sessions.append({**s, "session_id": row["session_id"], "session_no": i, "channel_identity": ident,
                                      "truth": business_facts(tools, j, s, customer["phone"])})
                journey_rows.append(row)
                next_sid += 1
        rows += journey_rows
        cards.append({
            "order": order, "journey_id": j["journey_id"], "required": order <= 4, "spec_hash": spec_hash(j),
            "spec": j, "valid": not issues, "issues": issues, "warnings": story_warnings(card_sessions),
            "sessions": card_sessions,
            "customer": {k: customer.get(k) for k in ("customer_id", "name", "honorific", "region", "phone", "zalo_id",
                                                      "fb_id", "sessions", "orders")} if customer else None,
            "persona": {k: persona.get(k) for k in ("persona_id", "style", "system_prompt", "patience_initial")} if persona else None,
            "product": {k: product.get(k) for k in ("sku", "name", "category", "list_price_vnd", "attributes")} if product else None,
        })
    return {"description": drafts.get("description", ""), "cards": cards, "rows": rows, "columns": columns}


def promote(source_root: Path, approved: set[str]) -> list[str]:
    """Append the rows of approved journeys to the journey sheet (journeys already there are skipped)."""
    built = build(source_root)
    path = journey_path(source_root)
    with path.open(encoding="utf-8-sig") as f:
        existing = {r["journey_id"] for r in csv.DictReader(f)}
    added = []
    rows = [r for r in built["rows"] if r["journey_id"] in approved and r["journey_id"] not in existing]
    if rows:
        with path.open("a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=built["columns"], lineterminator="\n")  # the sheet uses LF
            for r in rows:
                writer.writerow(r)
        added = sorted({r["journey_id"] for r in rows})
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description="Build / validate / promote draft journeys.")
    parser.add_argument("command", choices=["check", "promote"])
    args = parser.parse_args()
    source_root = resolve_source_root()
    if args.command == "check":
        built = build(source_root)
        for c in built["cards"]:
            mark = "OK " if c["valid"] else "ERR"
            print(f"{mark} {c['order']:>2}. {c['journey_id']} {'[C.4]' if c['required'] else '     '} {c['spec']['journey_name']}")
            for s in c["sessions"]:
                t = s["truth"]
                promos = ",".join(p["code"] for p in t["promos_applied"]) or "-"
                print(f"       {s['session_id']} {s['date']} {t['weekday']:<9} {s['channel']:<13} {t['sku']:<22} "
                      f"giá {t['final_price_vnd']:>10,} KM {promos:<22} tồn {t['stock_qty']} {t['shop_note'][:40]}")
            for issue in c["issues"]:
                print(f"       ! {issue}")
            for warning in c["warnings"]:
                print(f"       ~ {warning}")
        bad = [c["journey_id"] for c in built["cards"] if not c["valid"]]
        print(f"\n{len(built['cards'])} journeys, {len(built['rows'])} sessions, {len(bad)} invalid {bad}")
        sys.exit(1 if bad else 0)
    state_path = source_root.parent / "eval" / "review" / "journeys.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    built = build(source_root)
    approved = {c["journey_id"] for c in built["cards"]
                if c["valid"] and (state.get(c["journey_id"]) or {}).get("status") == "approved"
                and state[c["journey_id"]].get("spec_hash") == c["spec_hash"]}
    added = promote(source_root, approved)
    print(f"approved {sorted(approved)}; appended to {journey_path(source_root).name}: {added or 'nothing new'}")


if __name__ == "__main__":
    main()
