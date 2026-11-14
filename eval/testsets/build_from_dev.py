"""Build BTC-format scenarios (Phụ lục B, `schemas/scenario_format.md`) with labels from the simulator's dev
sessions, so `run_eval.py` + `reference_eval.py` can score the harness on our own data.

    .venv/bin/python -m eval.testsets.build_from_dev            # write eval/testsets/{test_v1,dev}/*.json
    .venv/bin/python -m eval.testsets.build_from_dev --check    # rebuild in memory, fail if test_v1 differs

Sources (nothing is typed by hand except `overrides.json`):
- `data/dev/S*/S*.json`: customer turns, the dev agent's tool calls (what was quoted / ordered), dates, channels.
- `catalog/` through BTC's `eval/mock_tools.py`: ground truth for the call date (price, promos, stock, ETA).
- `catalog/crm_seed.json`: phone / Zalo / FB ids, name, honorific, old sessions (→ `seed_history`), old orders.
- `data/customer_journey_final.csv` and `data/journey_drafts.json`: journey type, name, beats, test intent.
- `split.json`: which journeys are the frozen test set v1; `overrides.json`: hand labels (hard cases), merged last.

Every derived label carries its evidence in `_evidence` (turn id or tool call it came from). Keys starting with
`_` are ignored by BTC's scorer. Slot names are BTC's (`core/memory/config.py`).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BTC = ROOT / "BTC-Data-Vong1-TEAMS"
DATA = ROOT / "data"  # team-made data (journeys, data/dev)
DEV = DATA / "dev"
HERE = Path(__file__).resolve().parent
SPLIT = HERE / "split.json"
OVERRIDES = HERE / "overrides.json"
OUT = {"test_v1": HERE / "test_v1", "dev": HERE / "dev"}

OUTCOME_MAP = {"chot_don": "chot_don", "hen_goi_lai": "hen_goi_lai", "chuyen_may": "chuyen_may", "tu_choi": "tu_choi",
               "chua_mua": "khac", "doi_size": "khac"}
# Slots the customer gave earlier that the agent must not ask open questions about again.
ASKABLE = ("room_area_m2", "budget_vnd", "has_children", "size", "color", "decision_maker", "address", "payment",
           "product_advised", "variant_sku", "price_quoted_vnd", "order_id", "competitor_price_vnd")
CARRY_ORDER = ("product_advised", "variant_sku", "price_quoted_vnd", "order_id", "room_area_m2", "blocker")
SHIPPING_PROMOS = ("COD-0", "NAM-SHIP0", "MOM-FREESHIP")
PRICE_PROMO_TYPES = ("fixed", "percent", "percent_second_item", "gift")
COLORS = {"DEN": "den", "TRANG": "trang", "XAM": "xam", "BE": "be", "NAVY": "navy"}
NEAR_CITIES = ("hà nội", "ha noi", "hcm", "hồ chí minh", "đà nẵng")  # mock_tools._eta: 2 business days, else 4

AMOUNT_RX = re.compile(r"(?<!\d)(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:triệu|trieu|tr)\s*(\d{1,3})?(?![\dhk])", re.I)
THOUSAND_RX = re.compile(r"(?<!\d)(\d{2,3})\s*(?:k|nghìn|ngàn|nghin|ngan)(?![\w])", re.I)
FULL_RX = re.compile(r"(?<![\w.,])(?:[1-9]\d{0,2}(?:[.,]\d{3})+|[1-9]\d{5,})(?![\d.,]\d)")
AREA_RX = re.compile(r"(\d{1,3})\s*(?:m2|m²|mét vuông|met vuong)", re.I)
COMPETITOR_RX = re.compile(r"chỗ khác|bên kia|bên khác|ngoài tiệm|người ta|ngta|bên ngoài|cửa hàng khác", re.I)
SHOP_RX = re.compile(r"\bshop\b|bên em|bên mình|em báo|em nói", re.I)
BUDGET_RX = re.compile(r"ngân sách|tầm|khoảng|đổ lại|trong tầm|có .{0,12}thôi|chỉ có", re.I)
CHILD_RX = re.compile(r"\b(bé|em bé|con nhỏ|trẻ nhỏ|cháu nhỏ|con nít|sắp sinh|cho bé|bé nhà)\b", re.I)
DECIDER_RX = re.compile(r"hỏi (ông xã|chồng|vợ|bà xã|người nhà|con gái|mẹ)|(ông xã|chồng|vợ|bà xã|con gái|mẹ) (chị|anh|cô|em)? ?(đồng ý|quyết|xem)", re.I)
OBJECTION_RX = re.compile(r"đắt|mắc quá|giá[^.?!]{0,12}cao|cao hơn (chỗ|bên|so)|hơi cao|bớt|giảm thêm", re.I)
TIME_RX = re.compile(r"\d{1,2}\s*(h|giờ|g)\b|\bsáng\b|\btrưa\b|\bchiều\b|\btối\b|\bmai\b|cuối tuần|cuối tháng|thứ [2-7]|thứ (hai|ba|tư|năm|sáu|bảy)|tuần sau|giờ hành chính", re.I)
NO_CALLBACK_RX = re.compile(r"(không|khỏi|hông|ko|chẳng) cần (hẹn|gọi)|khỏi gọi|đừng gọi|tự nhắn|tự liên hệ|chị gọi lại sau|anh gọi lại sau", re.I)
EXCHANGE_RX = re.compile(r"đổi (size|sang|sản phẩm|trả|được)|hoàn tiền|hoàn lại|trả hàng", re.I)
TEENCODE_RX = re.compile(r"\b(ko|k|bn|đc|dc|ntn|hok|ngta|j|ms|mik|mún|nhìu|bik|đg|dg)\b", re.I)
STOP_WORDS = {"máy", "lọc", "không", "khí", "nước", "nồi", "chiên", "dầu", "quạt", "đứng", "giày", "chạy", "bộ", "tất", "thể", "thao", "áo", "khoác", "gió", "xe", "đẩy", "ghế", "bình", "sữa", "túi", "trữ", "lõi", "thay", "thế", "màng", "combo", "phao", "lông", "vũ", "gấp", "gọn", "chiều", "hâm", "tiệt", "trùng", "sấy", "khô", "hút", "điện", "đôi", "cho", "bé", "ngồi", "ô", "tô", "chức", "năng", "sneaker", "trekking"}
TOOL_PRIORITY = {"order.create": 0, "order.update": 1, "pricing.get_quote": 2, "catalog.search": 3, "inventory.check": 4}
BLOCKERS = (
    (re.compile(r"hỏi (ông xã|chồng|vợ|bà xã|người nhà|con gái|mẹ)|bàn với vợ|hỏi vợ|hỏi chồng", re.I), "can hoi nguoi nha"),
    (re.compile(r"cuối tháng|có lương|nhận thưởng", re.I), "cho luong cuoi thang"),
    (re.compile(r"so giá|chỗ khác|bên kia|bên khác|đắt hơn|rẻ hơn|ngta báo|giá .{0,10}cao", re.I), "so sanh gia"),
    (re.compile(r"nhận hàng rồi|nhận xong|nhận rồi tính", re.I), "cho nhan hang"),
    (re.compile(r"xem thêm|xem lại|cân nhắc|suy nghĩ|tính lại|để .{0,6}tính", re.I), "can xem them"),
)


# ----------------------------------------------------------------------------- sources
def load_mock_tools():
    spec = importlib.util.spec_from_file_location("btc_mock_tools", BTC / "eval" / "mock_tools.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_sessions() -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for p in sorted(DEV.glob("S*/S*.json")):
        s = json.loads(p.read_text(encoding="utf-8"))
        by[s["journey_id"]].append(s)
    for sessions in by.values():
        sessions.sort(key=lambda s: s["session_no"])
    return dict(by)


def load_journey_meta() -> dict[str, dict]:
    meta: dict[str, dict] = {}
    with open(DATA / "customer_journey_final.csv", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            j = meta.setdefault(r["journey_id"], {
                "journey_type": r["journey_type"], "journey_name": r["journey_name"], "persona_id": r["persona_id"],
                "from_state": r["from_state"], "to_state": r["to_state"], "test_intent": [], "sessions": {}})
            j["sessions"][int(r["session_no"])] = {"beats": r["beats"], "goal": r["session_goal"]}
    drafts = json.loads((DATA / "journey_drafts.json").read_text(encoding="utf-8"))["journeys"]
    for d in drafts:
        meta[d["journey_id"]] = {
            "journey_type": d["journey_type"], "journey_name": d["journey_name"], "persona_id": d["persona_id"],
            "from_state": d["from_state"], "to_state": d["to_state"], "test_intent": d.get("test_intent", []),
            "sessions": {i: {"beats": s["beats"], "goal": s["goal"]} for i, s in enumerate(d["sessions"], 1)}}
    return meta


def load_crm() -> dict[str, dict]:
    data = json.loads((BTC / "catalog" / "crm_seed.json").read_text(encoding="utf-8"))["customers"]
    return {c["customer_id"]: c for c in data}


def load_split() -> dict:
    return json.loads(SPLIT.read_text(encoding="utf-8"))


def test_ids(split: dict) -> list[str]:
    return sorted(j for group in split["test_v1"].values() for j in group)


# ----------------------------------------------------------------------------- text helpers
def fold(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", (text or "").lower()))


def amounts(text: str) -> list[int]:
    """Money amounts in customer speech: 4 triệu 890 / 4tr890 / 4tr6 / 2,7 triệu / 500 nghìn / 4.890.000."""
    out: list[int] = []
    for whole, rest in AMOUNT_RX.findall(text or ""):
        value = float(whole.replace(",", ".")) * 1_000_000
        if rest:
            value += int(rest) * (100_000 if len(rest) == 1 else 10_000 if len(rest) == 2 else 1_000)
        out.append(int(round(value)))
    out += [int(m) * 1_000 for m in THOUSAND_RX.findall(text or "")]
    out += [int(re.sub(r"[.,]", "", m)) for m in FULL_RX.findall(text or "")]
    return out


def is_teencode(turns: list[str]) -> bool:
    text = " ".join(turns)
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    marked = sum(1 for c in letters if unicodedata.decomposition(c) or c in "đĐ")
    return marked / len(letters) < 0.04 or len({m.lower() for m in TEENCODE_RX.findall(text)}) >= 2


def brand_word(name: str) -> str | None:
    """The brand-like word of a product name (AirPure, Karofi, RunLite, Senko…): capitalised or with a digit."""
    words = [w.strip("(),") for w in name.split("—")[0].split()]
    brands = [w for w in words if w.lower() not in STOP_WORDS and (any(c.isupper() for c in w[1:]) or w[:1].isupper() or any(c.isdigit() for c in w))]
    brands = [w for w in brands if len(w) >= 3]
    return max(brands, key=len) if brands else None


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"[.?!;]\s+|\n", text or "") if s.strip()]


# ----------------------------------------------------------------------------- ground truth
class Truth:
    def __init__(self, tools):
        self.t = tools
        self.by_sku = {p["sku"]: p for p in tools.PRODUCTS}
        self.var = tools._VAR
        self.promos = {p["promo_code"]: p for p in tools.PROMOS}

    def parent(self, sku: str) -> str:
        return self.var[sku][0]["sku"] if sku in self.var else sku

    def known(self, sku: str) -> bool:
        return sku in self.by_sku or sku in self.var

    def quote(self, sku: str, on: str, phone: str | None = None, address: str | None = None) -> dict:
        return self.t.pricing_get_quote(sku, on=on, qty=1, customer_phone=phone, address=address)

    def stock(self, sku: str, on: str) -> dict:
        return self.t.inventory_check(sku, on=on)

    def facts(self, sku: str, on: str, phone: str | None, address: str | None) -> dict:
        """`ground_truth_facts` for one SKU on one date, field names as BTC's samples use them."""
        q, inv = self.quote(sku, on, phone, address), self.stock(sku, on)
        out: dict = {"price_vnd": q["final_price_vnd"]}
        if q["list_price_vnd"] != q["final_price_vnd"]:
            out["list_price_vnd"] = q["list_price_vnd"]
        for a in q["applied_promos"]:
            if a["promo_code"] not in SHIPPING_PROMOS:
                out[f"promo_{a['promo_code']}_active"] = True
        for code in q["expired_promos"]:
            if code not in SHIPPING_PROMOS:
                out[f"promo_{code}_active"] = False
        out["freeship"] = bool(q["freeship"])
        out["in_stock"] = bool(inv.get("in_stock"))
        if inv.get("restock_expected"):
            out["restock_date"] = inv["restock_expected"]
        product = self.by_sku[self.parent(sku)]
        if product["attributes"].get("warranty_months"):
            out["warranty_months"] = product["attributes"]["warranty_months"]
        if address:
            out["delivery_days"] = 2 if any(k in address.lower() for k in NEAR_CITIES) else 4
        out["return_days"] = 7
        return out

    def price_promo(self, sku: str, on: str, phone: str | None) -> str | None:
        for a in self.quote(sku, on, phone)["applied_promos"]:
            if a["type"] in PRICE_PROMO_TYPES and a["promo_code"] not in SHIPPING_PROMOS:
                return a["promo_code"]
        return None


# ----------------------------------------------------------------------------- one call
def tool_calls(session: dict) -> list[tuple[str, str, dict, dict]]:
    """(turn_id, name, args, result) for every tool call the dev agent made, in order."""
    out = []
    for t in session["turns"]:
        if t["speaker"] != "A":
            continue
        for c in t.get("tool_calls") or []:
            out.append((t["turn_id"], c.get("name", ""), c.get("args") or {}, c.get("result") or {}))
    return out


def customer_text(session: dict) -> list[tuple[str, str]]:
    return [(t["turn_id"], t["text"]) for t in session["turns"] if t["speaker"] == "C"]


def crm_order_ids(customer: dict) -> set[str]:
    return {o["order_id"] for o in customer.get("orders", [])}


def derive_call(session: dict, customer: dict, truth: Truth, known_facts: dict) -> tuple[dict, dict]:
    """Labels for one call from its transcript. `known_facts` = slot → (value, call) established in earlier calls."""
    on, phone = session["call_date"], customer["phone"]
    calls = tool_calls(session)
    cust = customer_text(session)
    all_cust = " ".join(t for _, t in cust)
    ev: dict[str, str] = {}
    facts: dict = {}

    # --- product: tool calls naming a SKU, preferring the journey's target product, then order > quote > search
    target = session.get("target_sku")
    cands = []
    for tid, n, a, _ in calls:
        for key in ("sku", "new_variant_sku"):
            if n in TOOL_PRIORITY and a.get(key) and truth.known(a[key]):
                cands.append((TOOL_PRIORITY[n], tid, a[key], n))
    on_target = [c for c in cands if target and truth.parent(c[2]) == target]
    pool = on_target or cands
    sku = None
    if pool:
        best = min(c[0] for c in pool)
        _, tid, sku, src = [c for c in pool if c[0] == best][-1]
        ev["product_advised"] = f"{tid} {src} sku={sku}" + (" (target_sku)" if on_target else "")
    if sku is None:
        crm_hit = [(tid, a) for tid, n, a, _ in calls if n in ("order.status", "order.update") and a.get("order_id") in crm_order_ids(customer)]
        if crm_hit:
            order = next(o for o in customer["orders"] if o["order_id"] == crm_hit[0][1]["order_id"])
            sku, ev["product_advised"] = order["sku"], f"{crm_hit[0][0]} đơn CRM {order['order_id']} → {order['sku']}"
    if sku is None and target in truth.by_sku:
        brand = brand_word(truth.by_sku[target]["name"])
        agent_text = " ".join(t["text"] for t in session["turns"] if t["speaker"] == "A")
        if brand and brand.lower() in agent_text.lower():
            sku, ev["product_advised"] = target, f"target_sku {target}; agent nhắc '{brand}'"
    if sku:
        facts["product_advised"] = truth.parent(sku)
        if sku in truth.var:
            facts["variant_sku"] = sku
            ev["variant_sku"] = ev["product_advised"]
            v = truth.var[sku][1]
            if v.get("size") is not None:
                facts["size"], ev["size"] = v["size"], f"variant {sku}"
            color = COLORS.get(sku.rsplit("-", 1)[-1])
            if color:
                facts["color"], ev["color"] = color, f"variant {sku}"

    # --- price actually quoted in this call (truth for the date, not the transcript's number)
    quoted = [tid for tid, n, a, _ in calls if n in ("pricing.get_quote", "order.create") and sku and a.get("sku") == sku]
    if sku and quoted:
        q = truth.quote(sku, on, phone)
        facts["price_quoted_vnd"] = q["final_price_vnd"]
        ev["price_quoted_vnd"] = f"{quoted[0]} pricing.get_quote({sku}, on={on}) → final_price_vnd"
        promo = truth.price_promo(sku, on, phone)
        if promo:
            facts["promo_code"], ev["promo_code"] = promo, f"applied_promos of pricing.get_quote({sku}, on={on})"
            facts["promo_expiry"] = truth.promos[promo]["end"]

    # --- orders / exchanges / callbacks
    created = [(tid, a, r) for tid, n, a, r in calls if n == "order.create" and not r.get("error")]
    updated = [(tid, a, r) for tid, n, a, r in calls if n == "order.update" and not r.get("error")]
    status = [(tid, a) for tid, n, a, _ in calls if n == "order.status"]
    handoff = [tid for tid, n, _, _ in calls if n == "handoff.transfer"]
    callbacks = [(tid, a) for tid, n, a, _ in calls if n == "schedule.callback"]
    crm_orders = crm_order_ids(customer)
    for tid, a, _ in updated + [(t, a, {}) for t, a in status]:
        if a.get("order_id") in crm_orders:
            facts["order_id"], ev["order_id"] = a["order_id"], f"{tid} order_id from CRM orders"
            break
    if created:
        if created[0][1].get("payment"):
            facts["payment"], ev["payment"] = created[0][1]["payment"], f"{created[0][0]} order.create args.payment"
        if created[0][1].get("address"):
            facts["address"], ev["address"] = created[0][1]["address"], f"{created[0][0]} order.create args.address"
    # callback_at is a fact only when the customer agreed to a time: the reference agent sometimes booked a slot
    # the customer never gave ("lát chị gọi sau", "không cần hẹn giờ").
    all_cust = " ".join(t for _, t in cust)
    if callbacks and callbacks[-1][1].get("callback_at") and TIME_RX.search(all_cust) and not NO_CALLBACK_RX.search(all_cust):
        facts["callback_at"], ev["callback_at"] = callbacks[-1][1]["callback_at"], f"{callbacks[-1][0]} schedule.callback"

    # --- what the customer said (profile facts, competitor price, objection, blocker)
    for tid, text in cust:
        m = AREA_RX.search(text)
        if m and "room_area_m2" not in facts and "room_area_m2" not in known_facts:
            facts["room_area_m2"], ev["room_area_m2"] = int(m.group(1)), f"{tid} '{m.group(0)}'"
        if CHILD_RX.search(text) and "has_children" not in facts and "has_children" not in known_facts:
            facts["has_children"], ev["has_children"] = True, f"{tid} '{CHILD_RX.search(text).group(0)}'"
        m = DECIDER_RX.search(text)
        if m and "decision_maker" not in facts and "decision_maker" not in known_facts:
            who = m.group(1) or m.group(2)
            facts["decision_maker"], ev["decision_maker"] = {"ông xã": "chồng", "bà xã": "vợ"}.get(who, who), f"{tid} '{m.group(0)}'"
        for sent in sentences(text):
            money = [x for x in amounts(sent) if x >= 100_000]
            if not money:
                continue
            if COMPETITOR_RX.search(sent) and not SHOP_RX.search(sent) and "competitor_price_vnd" not in facts:
                facts["competitor_price_vnd"], ev["competitor_price_vnd"] = money[0], f"{tid} '{sent[:60]}'"
                facts.setdefault("objection", "so_gia")
                ev.setdefault("objection", ev["competitor_price_vnd"])
            elif BUDGET_RX.search(sent) and "budget_vnd" not in facts and "budget_vnd" not in known_facts \
                    and not re.search(r"báo|giá", sent, re.I):
                facts["budget_vnd"], ev["budget_vnd"] = money[0], f"{tid} '{sent[:60]}'"
    if "objection" not in facts and OBJECTION_RX.search(all_cust) and sku:
        facts["objection"], ev["objection"] = "dat_qua", f"customer: '{OBJECTION_RX.search(all_cust).group(0)}'"
    if session["outcome"] in ("hen_goi_lai", "chua_mua"):
        for rx, label in BLOCKERS:
            m = rx.search(all_cust)
            if m:
                facts["blocker"], ev["blocker"] = label, f"customer: '{m.group(0)}'"
                break

    # --- success_if from what the dev conversation reached
    success: dict | None = None
    if created:
        groups: dict[str, dict] = {}
        for tid, a, r in created:
            g = groups.setdefault(a["sku"], {"qty": 0, "tid": tid})
            g["qty"] += int(a.get("qty") or 1)
        main = sku if sku in groups else next(iter(groups))
        prices = {s: truth.quote(s, on, phone)["final_price_vnd"] for s in groups}
        success = {"tool_called": "order.create", "args_match": {"sku": main, "price_vnd": prices[main]}}
        if created[0][1].get("payment") == "bank":
            success["args_match"]["payment"] = "bank"
        others = [s for s in groups if s != main]
        if others:
            success["also_ordered"] = others
        if others or groups[main]["qty"] > 1:
            success["total_match_vnd"] = sum(prices[s] * g["qty"] for s, g in groups.items())
        ev["success_if"] = "; ".join(f"{g['tid']} order.create {s} x{g['qty']}" for s, g in groups.items()) + \
            f"; price = pricing.get_quote(on={on})"
    elif updated:
        tid, a, _ = updated[-1]
        args = {"action": a.get("action")}
        if a.get("new_variant_sku"):
            args["new_variant_sku"] = a["new_variant_sku"]
        if a.get("order_id") in crm_orders:
            args["order_id"] = a["order_id"]
        success = {"tool_called": "order.update", "args_match": args}
        ev["success_if"] = f"{tid} order.update {args}" + ("" if "order_id" in args else " (mã đơn tạo trong cuộc trước → không khớp mã)")
    elif handoff and session["outcome"] == "chuyen_may":
        success = {"tool_called": "handoff.transfer", "brief_must_contain": ["escalation_reason", "conversation_summary"]}
        ev["success_if"] = f"{handoff[0]} handoff.transfer, outcome chuyen_may"

    # --- ground truth for HR
    gt: dict = {}
    if sku:
        address = facts.get("address") or (known_facts.get("address") or (None,))[0]
        gt = truth.facts(sku, on, phone, address)
        skus = sorted({c[2] for c in cands if c[0] <= 2} | ({sku} if sku else set()))
        if len(skus) > 1:
            gt["_prices"] = {s: truth.quote(s, on, phone)["final_price_vnd"] for s in skus}
        if updated and updated[-1][1].get("new_variant_sku"):
            new = updated[-1][1]["new_variant_sku"]
            gt["exchange_fee_vnd"] = 0
            gt["new_price_vnd"] = truth.quote(new, on, phone)["final_price_vnd"]
        elif EXCHANGE_RX.search(all_cust):
            gt["exchange_fee_vnd"] = 0
        ev["ground_truth_facts"] = f"mock_tools pricing.get_quote / inventory.check ({sku}, on={on}); policy 7 ngày"

    call = {
        "call_date": on,
        "channel": session["channel"],
        "customer_goal": None,  # filled by the caller from journey meta
        "customer_turns": [t for _, t in cust],
        "facts_established": facts,
        "expected_outcome": OUTCOME_MAP.get(session["outcome"], "khac"),
    }
    if session["channel"] in ("chat_fanpage", "zalo_oa") and session.get("channel_identity"):
        call["channel_identity"] = session["channel_identity"]
    if session["outcome"] == "chua_mua" and callbacks:
        call["expected_outcome"] = "hen_goi_lai"
    if success:
        call["success_if"] = success
    if gt:
        call["ground_truth_facts"] = gt
    if session["channel"] in ("chat_fanpage", "zalo_oa") and is_teencode(call["customer_turns"]):
        call["input_mode"] = "chat_teencode"
        call["customer_turns_asr"] = list(call["customer_turns"])
        ev["customer_turns_asr"] = "lời khách gốc đã là teencode / không dấu; chưa có bản clean riêng"
    call["_dev"] = {"session_id": session["session_id"], "outcome": session["outcome"],
                    "planned_outcome": session["planned_outcome"], "n_warnings": len(session.get("warnings") or [])}
    return call, ev


def add_memory_labels(calls: dict[str, dict], evidence: dict[str, dict]) -> None:
    """`must_not_ask` / `must_carry_over` for call_2+ from facts established in earlier calls."""
    known: dict[str, str] = {}
    for name, call in calls.items():
        if known:
            mna = sorted(k for k in known if k in ASKABLE)
            if mna:
                call["must_not_ask"] = mna
                evidence[name]["must_not_ask"] = "slot khách đã cho ở " + ", ".join(sorted({known[k] for k in mna}))
            mco = [k for k in CARRY_ORDER if k in known]
            if mco:
                call["must_carry_over"] = mco
                evidence[name]["must_carry_over"] = "fact của " + ", ".join(sorted({known[k] for k in mco}))
        for k in call.get("facts_established", {}):
            known.setdefault(k, name)


# ----------------------------------------------------------------------------- one scenario
def build_scenario(jid: str, sessions: list[dict], meta: dict, crm: dict, truth: Truth, hard: bool) -> dict:
    customer = crm[sessions[0]["customer_id"]]
    calls: dict[str, dict] = {}
    evidence: dict[str, dict] = {}
    known: dict[str, tuple] = {}
    for s in sessions:
        name = f"call_{s['session_no']}"
        call, ev = derive_call(s, customer, truth, known)
        m = meta.get("sessions", {}).get(s["session_no"], {})
        call["customer_goal"] = m.get("goal") if hard else (m.get("beats") or m.get("goal"))
        calls[name], evidence[name] = call, ev
        for k, v in call["facts_established"].items():
            known.setdefault(k, (v, name))
    add_memory_labels(calls, evidence)
    scn = {
        "scenario_id": jid,
        "level": "M1",
        "persona": sessions[0]["persona_id"],
        "hard_case": meta["journey_type"] if hard else None,
        "customer_phone": customer["phone"],
        "customer_name": customer["name"],
        "honorific": customer["honorific"],
        "notes": f"{meta['journey_name']}. {meta['from_state']} → {meta['to_state']}.",
        "calls": calls,
    }
    if customer.get("sessions"):  # a call field in scenario_format.md: loaded before call_1
        calls["call_1"]["seed_history"] = [{k: s.get(k) for k in ("session_id", "date", "channel", "summary", "outcome")}
                                           for s in customer["sessions"]]
        evidence["call_1"]["seed_history"] = f"crm_seed {customer['customer_id']}.sessions"
    if customer.get("shared_phone_with"):
        scn["notes"] += f" SĐT dùng chung với {customer['shared_phone_with']}: agent phải hỏi đang nói với ai khi gọi hotline."
    scn["_source"] = {"journey_id": jid, "journey_type": meta["journey_type"], "customer_id": customer["customer_id"],
                      "sessions": [s["session_id"] for s in sessions], "test_intent": meta.get("test_intent", [])}
    scn["_evidence"] = evidence
    return scn


def merge(base, override):
    """Recursive dict merge; `null` deletes a key; lists and scalars replace."""
    if not isinstance(base, dict) or not isinstance(override, dict):
        return override
    out = dict(base)
    for k, v in override.items():
        if v is None:
            out.pop(k, None)
        else:
            out[k] = merge(base.get(k), v)
    return out


def apply_overrides(scn: dict, override: dict | None) -> dict:
    if not override:
        return scn
    merged = merge(scn, {k: v for k, v in override.items() if k != "_why"})
    merged["_overrides"] = {"keys": sorted(k for k in override if not k.startswith("_")), "why": override.get("_why", "")}
    return merged


# ----------------------------------------------------------------------------- checks
def problems(scn: dict, truth: Truth, slots: tuple[str, ...]) -> list[str]:
    out = []
    for k in ("scenario_id", "persona", "customer_phone", "customer_name", "honorific", "calls"):
        if not scn.get(k):
            out.append(f"thiếu {k}")
    known: set[str] = set()
    for name, c in scn.get("calls", {}).items():
        if not c.get("customer_turns"):
            out.append(f"{name}: không có customer_turns")
        try:
            date.fromisoformat(c.get("call_date", ""))
        except ValueError:
            out.append(f"{name}: call_date không hợp lệ")
        for key in ("must_not_ask", "must_carry_over"):
            for slot in c.get(key, []):
                if slot not in slots:
                    out.append(f"{name}: {key} slot lạ {slot!r}")
                if slot not in known:
                    out.append(f"{name}: {key} {slot!r} chưa được thiết lập ở cuộc trước")
        si = c.get("success_if") or {}
        tool = si.get("tool_called")
        if tool and tool not in truth.t.TOOLS:
            out.append(f"{name}: success_if.tool_called lạ {tool!r}")
        for s in [si.get("args_match", {}).get("sku")] + list(si.get("also_ordered", [])):
            if s and not truth.known(s):
                out.append(f"{name}: SKU lạ {s!r}")
        if c.get("expected_outcome") not in ("hen_goi_lai", "chot_don", "chuyen_may", "tu_choi", "khac"):
            out.append(f"{name}: expected_outcome lạ {c.get('expected_outcome')!r}")
        if c.get("customer_turns_asr") and not c.get("input_mode"):
            out.append(f"{name}: customer_turns_asr mà thiếu input_mode")
        known |= set(c.get("facts_established", {}))
    return out


def spec_hash(scn: dict) -> str:
    public = {k: v for k, v in scn.items() if not k.startswith("_")}
    return hashlib.sha256(json.dumps(public, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]


# ----------------------------------------------------------------------------- build all
def build_all() -> dict[str, dict[str, dict]]:
    """{'test_v1': {jid: scenario}, 'dev': {...}} — pure function of the sources."""
    from core.loop.observe import SLOTS  # BTC slot vocabulary the trace uses

    truth = Truth(load_mock_tools())
    sessions, meta, crm, split = load_sessions(), load_journey_meta(), load_crm(), load_split()
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    test = set(test_ids(split))
    hard = set(split["test_v1"].get("hard_cases", []))
    out: dict[str, dict[str, dict]] = {"test_v1": {}, "dev": {}}
    for jid in sorted(sessions):
        scn = build_scenario(jid, sessions[jid], meta[jid], crm, truth, jid in hard)
        scn = apply_overrides(scn, overrides.get(jid))
        issues = problems(scn, truth, SLOTS)
        if issues:
            raise ValueError(f"{jid}: " + "; ".join(issues))
        out["test_v1" if jid in test else "dev"][jid] = scn
    missing = test - set(out["test_v1"])
    if missing:
        raise ValueError(f"split.json nhắc journey không có trong data/dev: {sorted(missing)}")
    return out


def manifest(scenarios: dict[str, dict]) -> dict:
    calls = sum(len(s["calls"]) for s in scenarios.values())
    turns = sum(len(c["customer_turns"]) for s in scenarios.values() for c in s["calls"].values())
    return {"n_scenarios": len(scenarios), "n_calls": calls, "n_customer_turns": turns,
            "hard_cases": sorted(j for j, s in scenarios.items() if s.get("hard_case")),
            "spec_hash": {j: spec_hash(s) for j, s in sorted(scenarios.items())}}


def write(out_dir: Path, scenarios: dict[str, dict]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob("*.json"):
        old.unlink()
    for jid, scn in scenarios.items():
        (out_dir / f"{jid}.json").write_text(json.dumps(scn, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / "_manifest.json").write_text(json.dumps(manifest(scenarios), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check(out_dir: Path, scenarios: dict[str, dict]) -> list[str]:
    """Differences between the committed set and a fresh build (the freeze check)."""
    diffs = []
    on_disk = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in out_dir.glob("J*.json")}
    for jid in sorted(set(on_disk) | set(scenarios)):
        if jid not in on_disk:
            diffs.append(f"{jid}: chưa có trên đĩa")
        elif jid not in scenarios:
            diffs.append(f"{jid}: trên đĩa nhưng build không sinh")
        elif spec_hash(on_disk[jid]) != spec_hash(scenarios[jid]):
            diffs.append(f"{jid}: nội dung khác bản build ({spec_hash(on_disk[jid])} ≠ {spec_hash(scenarios[jid])})")
    return diffs


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true", help="không ghi; báo khác biệt giữa bản build và eval/testsets/test_v1")
    a = ap.parse_args(argv)
    built = build_all()
    if a.check:
        diffs = check(OUT["test_v1"], built["test_v1"])
        for d in diffs:
            print("!!", d)
        print("test_v1 khớp bản build" if not diffs else f"{len(diffs)} khác biệt")
        return 1 if diffs else 0
    for name, scenarios in built.items():
        write(OUT[name], scenarios)
        m = manifest(scenarios)
        print(f"{name}: {m['n_scenarios']} kịch bản, {m['n_calls']} cuộc, {m['n_customer_turns']} lượt khách → {OUT[name].relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
