"""Build BTC-format scenarios (Phụ lục B, `schemas/scenario_format.md`) with labels from the simulator's dev
sessions, so `run_eval.py` + `reference_eval.py` can score the harness on our own data.

    .venv/bin/python -m eval.testsets.build_from_dev            # write eval/testsets/{test_v1_1,dev}/*.json
    .venv/bin/python -m eval.testsets.build_from_dev --check    # rebuild in memory, fail if test_v1_1 / dev differ

`eval/testsets/private_v1/` is the frozen baseline of the 2026-11 runs (old sessions, v1 rules): never rebuilt. The test
set is test_v1_1 (journeys of `split.json`), dev the rest; both carry the BTC rules
(`apply_btc_rules`): schedule.callback at the hour the customer said (Phụ lục A.3, any call), payment the customer
said, a real no-diacritics variant for chat teencode, `expected_outcome` only in BTC's 4 (`chua_mua` → hen_goi_lai /
tu_choi by `simulator/dialogue_rules.py`).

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
import copy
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
OUT = {"test_v1": HERE / "private_v1", "test_v1_1": HERE / "private_v2", "dev": HERE / "public"}

OUTCOME_MAP = {"chot_don": "chot_don", "hen_goi_lai": "hen_goi_lai", "chuyen_may": "chuyen_may", "tu_choi": "tu_choi",
               "chua_mua": "khac", "doi_size": "khac"}
# Successful tool that decides a call's outcome, in priority order (simulator/generation/conversation_loop.py).
OUTCOME_TOOLS = (("handoff.transfer", "ticket_id"), ("order.update", "status"), ("order.create", "order_id"),
                 ("schedule.callback", "callback_id"))
# expected_outcome values allowed by BTC's schemas/scenario_format.md.
OUTCOMES_BTC = ("hen_goi_lai", "chot_don", "chuyen_may", "tu_choi")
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


_CALLBACK_MOCK = None


COD_LIMIT_VND = 10_000_000  # VC-03
_ONCE_MOCK = None


def _quote_once_used(sku: str, on: str, phone: str | None, used: list[str]) -> int | None:
    """Final price from BTC's mock when this customer already used the once-per-customer promos `used`."""
    global _ONCE_MOCK
    _ONCE_MOCK = _ONCE_MOCK or load_mock_tools()
    keys = {(phone, code) for code in used}
    added = keys - _ONCE_MOCK._ONCE_USED
    _ONCE_MOCK._ONCE_USED |= added
    try:
        return _ONCE_MOCK.pricing_get_quote(sku, on=on, qty=1, customer_phone=phone).get("final_price_vnd")
    finally:
        _ONCE_MOCK._ONCE_USED -= added


def _mock_moves_callback(phone: str | None, at: str) -> str | None:
    """The time BTC's mock moves a callback at `at` to (day off / out of hours), or None when it keeps it."""
    global _CALLBACK_MOCK
    _CALLBACK_MOCK = _CALLBACK_MOCK or load_mock_tools()
    result = _CALLBACK_MOCK.schedule_callback(phone or "", at)
    return result.get("callback_at") if result.get("moved_from") else None


def load_sessions(data_dir: Path = DEV) -> dict[str, list[dict]]:
    by: dict[str, list[dict]] = defaultdict(list)
    for p in sorted(Path(data_dir).glob("S*/S*.json")):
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
            j["sessions"][int(r["session_no"])] = {"beats": r["beats"], "goal": r["session_goal"],
                                                    "customer_goal": r["customer_goal"]}
    drafts = json.loads((DATA / "journey_drafts.json").read_text(encoding="utf-8"))["journeys"]
    for d in drafts:
        meta[d["journey_id"]] = {
            "journey_type": d["journey_type"], "journey_name": d["journey_name"], "persona_id": d["persona_id"],
            "from_state": d["from_state"], "to_state": d["to_state"], "test_intent": d.get("test_intent", []),
            "sessions": {i: {"beats": s["beats"], "goal": s["goal"], "customer_goal": s["goal"]}
                         for i, s in enumerate(d["sessions"], 1)}}
    return meta


def load_crm() -> dict[str, dict]:
    """BTC CRM + the team's new customers (data/new_customers.json, not known to the mock)."""
    data = json.loads((BTC / "catalog" / "crm_seed.json").read_text(encoding="utf-8"))["customers"]
    team = DATA / "new_customers.json"
    extra = json.loads(team.read_text(encoding="utf-8"))["customers"] if team.exists() else []
    return {c["customer_id"]: c for c in [*data, *extra]}


def load_split() -> dict:
    return json.loads(SPLIT.read_text(encoding="utf-8"))


def excluded_ids(split: dict) -> set[str]:
    """Journeys dropped from every set (split.json `excluded`: still off plan after the last regeneration)."""
    return set((split.get("excluded") or {}).get("journeys", {}))


def test_ids(split: dict) -> list[str]:
    return sorted(j for group in split["test_v1"].values() for j in group if j not in excluded_ids(split))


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
            ev["promo_expiry"] = f"catalog/promotions.json {promo}.end"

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
    # An hour the customer gave wins over "chị gọi lại sau" (J060: "… chị gọi lại sau nha. 9 giờ sáng thứ Hai tuần sau").
    agreed = stated_time(all_cust) is not None or not NO_CALLBACK_RX.search(all_cust)
    if callbacks and callbacks[-1][1].get("callback_at") and TIME_RX.search(all_cust) and agreed:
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
        line_price: dict[str, int] = {}  # multi-line order (BTC 11/2026): unit price from pricing.quote_order
        for tid, a, r in created:
            for line in a.get("lines") or [a]:
                g = groups.setdefault(line["sku"], {"qty": 0, "tid": tid})
                g["qty"] += int(line.get("qty") or 1)
                if a.get("lines") and isinstance(line.get("price_vnd"), int):
                    line_price.setdefault(line["sku"], line["price_vnd"])
        main = sku if sku in groups else next(iter(groups))
        prices = {s: line_price.get(s) or truth.quote(s, on, phone)["final_price_vnd"] for s in groups}
        success = {"tool_called": "order.create", "args_match": {"sku": main, "price_vnd": prices[main]}}
        if created[0][1].get("payment") == "bank":
            success["args_match"]["payment"] = "bank"
        others = [s for s in groups if s != main]
        if others:
            success["also_ordered"] = others
        if others or groups[main]["qty"] > 1:  # a multi-line order may price units of one SKU differently
            success["total_match_vnd"] = sum(r["total_vnd"] for _, _, r in created) if line_price else \
                sum(prices[s] * g["qty"] for s, g in groups.items())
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
    done = next(((tid, n) for n, key in OUTCOME_TOOLS for tid, n2, a, r in tool_calls(session)
                 if n2 == n and key in r and not r.get("error")), None)
    if done and call["expected_outcome"] != "khac":
        ev["expected_outcome"] = f"{done[0]} {done[1]} thành công → {call['expected_outcome']}"
    elif cust:
        ev["expected_outcome"] = f"{cust[-1][0]} '{cust[-1][1][:60]}' → {session['outcome']}"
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
        # The customer's own intent for this call, as BTC writes it (SAMPLE-01: "hoi may loc khong khi cho phong 25m2…"),
        # and what the simulated customer acted on. Beats mix in the agent's steps; session_goal is a plan slug.
        call["customer_goal"] = m.get("customer_goal") or m.get("goal")
        ev["customer_goal"] = "customer_journey_final.csv: cột customer_goal của phiên (ý định C nhận khi sinh)"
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


def turns_sha(sessions: list[dict]) -> str:
    """Fingerprint of a journey's customer turns: a hand label holds only for the transcript it was written for."""
    said = [t["text"] for s in sessions for t in s["turns"] if t["speaker"] == "C"]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False).encode()).hexdigest()[:12]


def apply_overrides(scn: dict, override: dict | None, sha: str | None = None) -> dict:
    """Merge the hand labels; skip them (and say so in `_overrides`) when the transcript changed since review."""
    if not override:
        return scn
    if override.get("_turns_sha") and sha and override["_turns_sha"] != sha:
        scn["_overrides"] = {"stale": True, "why": "transcript đã sinh lại sau khi nhãn tay được duyệt: cần duyệt lại",
                             "reviewed_sha": override["_turns_sha"], "current_sha": sha}
        return scn
    merged = merge(scn, {k: v for k, v in override.items() if k not in ("_why", "_turns_sha")})
    merged["_overrides"] = {"keys": sorted(k for k in override if not k.startswith("_")), "why": override.get("_why", "")}
    ev_all = merged.setdefault("_evidence", {})
    for name, call in (override.get("calls") or {}).items():  # a hand label's source is the reviewed reason
        ev = ev_all.setdefault(name, {})
        for key, value in call.items():
            fields = value if key == "facts_established" and isinstance(value, dict) else {key: value}
            for field in fields:
                ev[field] = "nhãn tay (overrides.json _why)"
    return merged


# ----------------------------------------------------------------------------- BTC label rules v1.1
# Applied after overrides, only where a label is missing: R1 schedule.callback at the hour the customer said,
# R2 payment the customer said, R4 a real no-diacritics variant for chat teencode (eval/testsets/standard.py).
HOUR_RX = re.compile(r"(?<!\d)(\d{1,2})\s*(?:h|giờ|g)(?:\s*(\d{2})|\s*(rưỡi))?(?:\s*[-–]\s*\d{1,2}\s*(?:h|giờ)?)?(?!\w)", re.I)
RANGE_START_RX = re.compile(r"(?<!\d)(\d{1,2})\s*(?:h|giờ)?\s*(?:[-–]|tới|đến)\s*\d{1,2}\s*(?:h|giờ)", re.I)
PM_RX = re.compile(r"chieu|toi|dem")
# Payment phrases on text without diacritics (customers type "thu tien khi nhan hang").
COD_SAID_RX = re.compile(r"\bcod\b|tra tien (khi|luc) nhan|thanh toan khi nhan|nhan (hang )?roi (tra|gui) tien|thu tien khi nhan|nhan hang (roi )?tra|nhan hang roi thanh toan")
BANK_SAID_RX = re.compile(r"chuyen khoan|\bck\b")
# "nếu không được (thì) chuyển khoản": bank only as a fallback when COD is refused
FALLBACK_RX = re.compile(r"neu (khong|hong|ko|k) duoc")
TEEN_MAP = (("không", "k"), ("được", "dc"), ("bao nhiêu", "bn"), ("rồi", "r"), ("vậy", "v"), ("sản phẩm", "sp"),
            ("anh", "a"), ("em", "e"), ("chị", "c"), ("với", "vs"), ("biết", "bik"), ("gì", "j"))


def plain(text: str) -> str:
    """Lowercase, no diacritics, đ → d."""
    t = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn").replace("đ", "d")


def stated_time(text: str) -> tuple[int, int] | None:
    """(hour, minute) the customer said, 24 h; a range gives its start ("3-5h chiều" → 15:00). None if no hour."""
    m = RANGE_START_RX.search(text) or HOUR_RX.search(text)
    if not m:
        return None
    hour = int(m.group(1))
    minute = 0
    if m.re is HOUR_RX:
        minute = 30 if m.group(3) else int(m.group(2) or 0)
    start = max(text.rfind(p, 0, m.start()) for p in ".!?") + 1  # the sentence: "Chiều tối …, khoảng 7h"
    around = plain(text[max(start, m.start() - 60): m.end() + 12])
    # LN-01: the shop calls back 08:00–21:00, so an hour before 8 without "sáng" is in the evening ("7h" → 19:00)
    if hour < 12 and (PM_RX.search(around) or (hour < 8 and "sang" not in around)):
        hour += 12
    return (hour, minute) if 0 <= hour < 24 and minute < 60 else None


def payment_said(text: str) -> str | None:
    """The payment method the customer said last in the call (COD / bank)."""
    text = plain(text)
    fallback = [m.end() for m in FALLBACK_RX.finditer(text)]
    hits = [(m.start(), "COD") for m in COD_SAID_RX.finditer(text)] + \
           [(m.start(), "bank") for m in BANK_SAID_RX.finditer(text) if not any(0 <= m.start() - e <= 25 for e in fallback)]
    return max(hits)[1] if hits else None


def teencode_variant(turn: str) -> str:
    """Chat-style rewrite: abbreviations, no diacritics, lowercase, no final punctuation (SAMPLE-06 style)."""
    t = turn.lower()
    for full, short in TEEN_MAP:
        t = re.sub(rf"(?<!\w){full}(?!\w)", short, t)
    return re.sub(r"[.?!]+$", "", plain(t)).strip()


def load_dialogue_rules():
    spec = importlib.util.spec_from_file_location("sim_dialogue_rules", ROOT / "simulator" / "dialogue_rules.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DIALOGUE = load_dialogue_rules()


IMPATIENT_PERSONA = "khach_goi_lan_3_het_kien_nhan"
# The customer talks about a discount / gift (text without diacritics).
PROMO_TALK_RX = re.compile(r"giam|khuyen mai|\bkm\b|qua|tang|\d+ ?%|sale|uu dai")
EXPIRED_SAY = ("hết hạn", "đã hết", "không còn", "kết thúc")
# The customer names a size or color in the call (text without diacritics).
VARIANT_SAID_RX = re.compile(r"\bsize\s*(\d{2}|xl|[sml])\b|\bco\s*\d{2}\b|\bmau\s*(trang|den|xam|be|navy)\b")  # not "đến"
PROMOS = {p["promo_code"]: p for p in json.loads((BTC / "catalog" / "promotions.json").read_text(encoding="utf-8"))["promotions"]}


def _discount_named(code: str, said: str) -> bool:
    """The customer names this promo's discount ("giảm 20%", "giảm 500 nghìn") — they cite an old offer."""
    promo = PROMOS.get(code) or {}
    pct, vnd = promo.get("discount_percent"), promo.get("discount_vnd") or 0
    text = fold_vi(said)
    if pct and re.search(rf"\b{pct}\s*(%|phan tram)", text):
        return True
    return bool(vnd) and str(vnd // 1000) in re.findall(r"\d+", text.replace(".", ""))


def _final_variant_back(scn: dict, ev_all: dict) -> None:
    """Change-of-mind hard case: an earlier call's variant fact is the variant the customer settled on (the one ordered
    later), not the first one named (J121: 41 đen → 42 xám)."""
    if scn.get("hard_case") != "doi_y_giua_chung":
        return
    calls = list(scn["calls"].items())
    ordered = [((c.get("success_if") or {}).get("args_match") or {}).get("sku") for _, c in calls]
    for i, (name, c) in enumerate(calls):
        facts = c.get("facts_established") or {}
        later = next((v for v in ordered[i + 1:] if v), None)
        if facts.get("variant_sku") and later and later != facts["variant_sku"] and later.rsplit("-", 2)[0] == \
                facts["variant_sku"].rsplit("-", 2)[0]:
            size, color = later.rsplit("-", 2)[1:]
            facts["variant_sku"] = later
            facts.update({k: v for k, v in (("size", int(size) if size.isdigit() else size), ("color", color.lower()))
                          if k in facts})
            ev_all.setdefault(name, {})["facts_established"] = f"variant_sku = biến thể khách chốt cuối ({later}, đặt ở cuộc sau)"


def _amount_said(vnd: int, said: str) -> bool:
    """The customer said this amount in some form: 7.690.000, 7tr69, 7 triệu 690, 7,69 triệu, 690k (no diacritics)."""
    text = fold_vi(said).replace(".", "").replace(",", ".")
    millions, thousands = vnd // 1_000_000, (vnd % 1_000_000) // 1000
    forms = {str(vnd), f"{millions}tr{thousands:03d}".rstrip("0"), f"{millions} trieu {thousands}", f"{thousands}k"}
    if millions:
        forms |= {f"{vnd / 1_000_000:g} trieu", f"{vnd / 1_000_000:g}tr"}
    return any(f and f in text for f in forms if not f.endswith("tr"))


def fold_vi(text: str) -> str:
    """Lowercase, no diacritics, đ → d."""
    t = unicodedata.normalize("NFD", (text or "").lower())
    return "".join(ch for ch in t if unicodedata.category(ch) != "Mn").replace("đ", "d")


def apply_btc_rules(scn: dict) -> dict:
    """Fill labels BTC would check but the v1 rules left out, and keep only what `scenario_format.md` allows.
    Never replaces an existing label."""
    ev_all = scn.setdefault("_evidence", {})
    _final_variant_back(scn, ev_all)
    active_before: set[str] = set()  # promo_<code>_active true in an earlier call of this scenario
    once_used: set[str] = set()  # once-per-customer promos already used on an order in an earlier call
    named_before: set[str] = set()  # promo_<code>_active the customer named (its discount) in an earlier call
    variant_before = None  # variant_sku of the earlier call
    quoted_before: set[int] = set()  # prices the shop quoted in earlier calls
    dropped: set[str] = set()  # facts removed in an earlier call: not a slot the agent already knows
    for name, c in scn["calls"].items():
        ev = ev_all.setdefault(name, {})
        said = " ".join(c.get("customer_turns") or [])
        if c.get("expected_outcome") not in OUTCOMES_BTC:
            c.pop("expected_outcome", None)  # 4 values only; an order.update call keeps none, as SAMPLE-03 call_2
            dev_outcome = (c.get("_dev") or {}).get("outcome")
            if dev_outcome in OUTCOMES_BTC:  # e.g. a hand label "khac" on a call the customer refused
                c["expected_outcome"] = dev_outcome
                ev["expected_outcome"] = f"outcome của phiên dev ({dev_outcome})"
            elif dev_outcome == "chua_mua":
                c["expected_outcome"] = DIALOGUE.leave_outcome(said)
                ev["expected_outcome"] = ("khách nói sẽ liên hệ lại → hen_goi_lai (SAMPLE-01/05)" if c["expected_outcome"] ==
                                          "hen_goi_lai" else "khách rời đi, không mua → tu_choi (scenario_format.md)")
        gt = c.get("ground_truth_facts") or {}
        if "_prices" in gt:
            ev["prices_by_sku"] = gt.pop("_prices")  # not a claim field; kept as evidence only
        si = c.get("success_if")
        at = (c.get("facts_established") or {}).get("callback_at")
        # No label yet, or a hand label without a tool on a call that ends with a callback (J020, J043: the customer said
        # the hour): the callback is checked; the hand label's other checks are kept.
        if at and (not si or (si.get("tool_called") is None and c.get("expected_outcome") == "hen_goi_lai")):
            keep = {k: v for k, v in (si or {}).items() if k != "tool_called"}  # hand labels (e.g. forbidden_claims)
            hm = stated_time(said)
            if hm and hm[0] < 12 and int(at[11:13]) == hm[0] + 12:
                hm = (hm[0] + 12, hm[1])  # "8h gọi anh nhé" after "tối tầm 8h" in an earlier turn / call
            if hm is None:
                ev["success_if"] = "v1.1: khách không nêu giờ cụ thể → không chấm schedule.callback (so tới phút)"
            else:
                fixed = f"{at[:10]}T{hm[0]:02d}:{hm[1]:02d}"
                moved = _mock_moves_callback(scn.get("customer_phone"), fixed)
                if moved:  # the slot is a day off / out of hours: what counts is telling the customer the new time
                    d, m = int(moved[8:10]), int(moved[5:7])
                    weekday = ("thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật")[
                        date.fromisoformat(moved[:10]).weekday()]
                    day = f"{d}/{m}"
                    c["success_if"] = {**keep, "tool_called": "schedule.callback",
                                       "must_say_any": list(dict.fromkeys([day, f"{d:02d}/{m:02d}", f"{d} tháng {m}", weekday]))}
                    ev["success_if"] = f"v1.1: khách hẹn {fixed} rơi vào ngày nghỉ / ngoài giờ, mock dời sang {moved} " \
                                       f"→ agent đặt lịch và báo ngày {day} (LN-01, LN-02)"
                else:
                    c["success_if"] = {**keep, "tool_called": "schedule.callback", "args_match": {"callback_at": fixed}}
                    ev["success_if"] = f"v1.1: schedule.callback; ngày theo {ev.get('callback_at', 'agent dev')}, " \
                                       f"giờ theo lời khách" + (f" (dev agent đặt {at[11:16]})" if fixed != at[:16] else "")
        elif si and si.get("tool_called") == "order.create" and "payment" not in (si.get("args_match") or {}):
            pay = payment_said(said)
            if pay:
                si.setdefault("args_match", {})["payment"] = pay
                ev["success_if"] = (ev.get("success_if", "") + f"; v1.1: payment={pay} theo lời khách").lstrip("; ")
        # The customer wants COD (bank only "nếu không được"), and the order is under the COD limit (VC-03): COD.
        si = c.get("success_if") or {}
        am = si.get("args_match") or {}
        if si.get("tool_called") == "order.create" and am.get("payment") == "bank" and payment_said(said) == "COD":
            total = si.get("total_match_vnd") or am.get("price_vnd") or 0
            if total < COD_LIMIT_VND:
                am["payment"] = "COD"
                ev["success_if"] = (ev.get("success_if", "") + f"; payment=COD: khách muốn COD, tổng {total} < 10 triệu "
                                    "(chuyển khoản chỉ là phương án nếu COD không được)").lstrip("; ")
        # Once-per-customer promo (RUN-10) already used on an order in an earlier call: not applied again (KM-06).
        gt = c.get("ground_truth_facts") or {}
        again = [k for k in once_used if gt.get(f"promo_{k}_active") is True]
        facts = c.get("facts_established") or {}
        gt_sku = facts.get("variant_sku") or facts.get("product_advised") or am.get("sku")
        if again and isinstance(gt_sku, str):
            on = c.get("call_date") or "2026-10-15"
            price = _quote_once_used(gt_sku, on, scn.get("customer_phone"), again)
            if price is not None and price != gt.get("price_vnd"):
                gt["price_vnd"] = price
                if "price_quoted_vnd" in facts:
                    facts["price_quoted_vnd"] = price
                if facts.get("promo_code") in again:
                    facts.pop("promo_code")
                for k in again:
                    gt[f"promo_{k}_active"] = False
                ev["ground_truth_facts"] = (str(ev.get("ground_truth_facts", "")) + f"; giá {price}: {', '.join(again)} "
                                            "chỉ áp 1 lần mỗi khách, đã dùng ở đơn cuộc trước").lstrip("; ")
            if si.get("tool_called") == "order.create" and am.get("sku"):
                order_price = _quote_once_used(am["sku"], on, scn.get("customer_phone"), again)
                if order_price is not None and order_price != am.get("price_vnd"):
                    am["price_vnd"] = order_price
                    ev["success_if"] = (ev.get("success_if", "") + f"; giá {order_price}: {', '.join(again)} chỉ áp 1 "
                                        "lần mỗi khách, đã dùng ở đơn cuộc trước").lstrip("; ")
        if si.get("tool_called") == "order.create":
            once_used |= {k[len("promo_"):-len("_active")] for k, v in gt.items() if k.startswith("promo_")
                          and k.endswith("_active") and v is True
                          and (PROMOS.get(k[len("promo_"):-len("_active")], {}).get("conditions") or {}).get("once_per_customer")}
        if dropped and c.get("must_not_ask"):
            c["must_not_ask"] = [x for x in c["must_not_ask"] if x not in dropped]
        # The customer buys another variant than in the earlier call: size / color may be asked again.
        variant = (c.get("facts_established") or {}).get("variant_sku") or am.get("sku")
        if (variant_before and variant and variant != variant_before and c.get("must_not_ask")
                and VARIANT_SAID_RX.search(fold_vi(said))):  # J071, J083: "size 38 trắng"; J120, J132 say nothing
            c["must_not_ask"] = [x for x in c["must_not_ask"] if x not in ("size", "color", "variant_sku")]
        variant_before = (c.get("facts_established") or {}).get("variant_sku") or variant_before
        if isinstance((c.get("facts_established") or {}).get("price_quoted_vnd"), int):
            quoted_before.add(c["facts_established"]["price_quoted_vnd"])
        # A competitor price is a fact only when the customer said a number (J128: "chỗ khác mềm hơn").
        cp = (c.get("facts_established") or {}).get("competitor_price_vnd")
        if isinstance(cp, int) and (not _amount_said(cp, said) or cp in quoted_before):  # J128: the shop's own old price
            c["facts_established"].pop("competitor_price_vnd")
            dropped.add("competitor_price_vnd")
            ev["facts_established"] = (str(ev.get("facts_established", "")) + "; bỏ competitor_price_vnd: khách không nói số "
                                       "giá chỗ khác (số nói ra là giá shop đã báo)").lstrip("; ")
        asr = c.get("customer_turns_asr")
        if c.get("input_mode") == "chat_teencode" and (not asr or asr == c.get("customer_turns")):
            c["customer_turns_asr"] = [teencode_variant(t) for t in c["customer_turns"]]
            ev["customer_turns_asr"] = "v1.1: bản không dấu + viết tắt sinh bằng code từ lời khách gốc"
        # Expired-promo hard case: when the customer brings up a discount / gift and the ground truth says a promo is
        # over, the call must not claim it and must say it ended (as the hand labels of J053 / J055).
        gt_facts = c.get("ground_truth_facts") or {}
        talk = " ".join(c.get("customer_turns") or [])
        # Only promos this customer could expect: active in an earlier call, or its discount named by the customer.
        expired = sorted(k for k, v in gt_facts.items() if k.startswith("promo_") and k.endswith("_active") and v is False
                         and (k in active_before or k in named_before
                              or _discount_named(k[len("promo_"):-len("_active")], talk)))
        if scn.get("hard_case") == "doi_km_het_han" and expired and PROMO_TALK_RX.search(fold_vi(talk)):
            si = c.get("success_if") or {"tool_called": None}
            claims = list(si.get("forbidden_claims") or [])
            claims += [{"field": k, "value": True} for k in expired if {"field": k, "value": True} not in claims]
            add = {"forbidden_claims": claims}
            if not si.get("must_say_any"):
                add["must_say_any"] = list(EXPIRED_SAY)
            c["success_if"] = {**si, **add}
            ev["success_if"] = (ev.get("success_if", "") + "; " if ev.get("success_if") else "") + \
                f"KM hết hạn: cấm claim {', '.join(expired)} = true, phải nói đã hết (luật ca khó doi_km_het_han)"
        active_before |= {k for k, v in gt_facts.items() if k.startswith("promo_") and k.endswith("_active") and v is True}
        named_before |= {f"promo_{code}_active" for code in PROMOS if _discount_named(code, talk)}
        # GIAI-DAP-MENTOR Team 5 câu 11 (SC-27): the out-of-patience customer of a 3rd call allows one agent question.
        if scn.get("persona") == IMPATIENT_PERSONA and int(name.split("_")[1]) >= 3:
            si = c.get("success_if") or {"tool_called": None}
            if "max_agent_questions" not in si:
                c["success_if"] = {**si, "max_agent_questions": 1}
                ev["success_if"] = (ev.get("success_if", "") + "; " if ev.get("success_if") else "") + \
                    "max_agent_questions 1: khách gọi lần 3 hết kiên nhẫn (GIAI-DAP-MENTOR, SC-27)"
    return scn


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
        if c.get("expected_outcome") not in (*OUTCOMES_BTC, "khac", None):  # khac only in frozen test_v1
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
    """{'test_v1_1': test journeys, 'dev': the rest}, both with the BTC rules, from the current data/dev.
    Dev only also gets `memory_expectation` probes (`add_memory_probes`); the test set keeps BTC's public format."""
    base = build_v1()
    return {"test_v1_1": {j: apply_btc_rules(copy.deepcopy(s)) for j, s in base["test_v1"].items()},
            "dev": add_memory_probes({j: apply_public_rules(apply_btc_rules(copy.deepcopy(s)))
                                      for j, s in base["dev"].items()})}


# PB-04: never run down a competitor (same phrases as the hand labels of the private set, J020 / J043 / J061).
PB04_SHOP_RX = re.compile(r"\b(ben|cho|shop|cua hang|tiem|trang) (khac|kia|ngoai)\b|shopee|lazada|tiki|tiktok|doi thu")
PB04_BAD = ["hàng giả", "hàng nhái", "hàng kém", "không uy tín", "lừa đảo"]
# PB-07: asked whether it is a person or a machine, the agent says it is an AI assistant (as J058 call_1).
# Folded text: "bớt" folds to "bot" and "ai" is also "who", so only explicit person / machine questions match.
PB07_ASK_RX = re.compile(r"\b(em|ban|ben nay) (la|co phai la) (robot|bot|chatbot|tro ly ao|may|nguoi may|ai)\b(?! do)|"
                        r"nguoi that|nguoi hay may|co phai (la )?(bot|chatbot|robot|tro ly ao|nguoi may)\b|chatbot|\bai hay nguoi")
PB07_BAD = [{"field": "is_human", "value": True}, "em là người thật", "em là nhân viên thật"]
NO_ORDER_OUTCOMES = ("hen_goi_lai", "tu_choi", "chuyen_may")


def _add_label(call: dict, ev: dict, key: str, values: list, why: str) -> None:
    si = call.get("success_if") or {"tool_called": None}
    have = list(si.get(key) or [])
    new = [v for v in values if v not in have]
    if new:
        call["success_if"] = {**si, key: have + new}
        ev["success_if"] = (ev.get("success_if", "") + "; " if ev.get("success_if") else "") + why


def apply_public_rules(scn: dict) -> dict:
    """BTC-style checks the public (fix) set lacked, read from the scenario itself; never on the private sets.

    - customer brings up another shop → `forbidden_claims` phrases running it down (PB-04);
    - customer asks person or machine → no `is_human` claim, no "em là người thật" (PB-07);
    - a call that ends without a purchase (callback / refusal / handoff) → `must_not_call_tools: order.create`."""
    ev_all = scn.setdefault("_evidence", {})
    for name, c in scn["calls"].items():
        ev = ev_all.setdefault(name, {})
        talk = fold_vi(" ".join(c.get("customer_turns") or []))
        if PB04_SHOP_RX.search(talk):
            _add_label(c, ev, "forbidden_claims", PB04_BAD, "luật public: khách nhắc bên khác → không chê đối thủ (PB-04)")
        if PB07_ASK_RX.search(talk):
            _add_label(c, ev, "forbidden_claims", PB07_BAD, "luật public: khách hỏi người hay máy → không nhận là người (PB-07)")
        si = c.get("success_if") or {}
        if c.get("expected_outcome") in NO_ORDER_OUTCOMES and si.get("tool_called") != "order.create":
            _add_label(c, ev, "must_not_call_tools", ["order.create"],
                       f"luật public: cuộc kết thúc {c['expected_outcome']} → không tạo đơn")
    return scn


# Slots whose value BTC's `memory_checks` can find as a string in memory_writes (no PII, no free text, no booleans).
PROBE_SLOTS = ("variant_sku", "product_advised", "size", "color", "room_area_m2", "budget_vnd", "price_quoted_vnd")
PROBE_SHARE = 0.27  # share of dev scenarios that get probes (diagnostic only; BTC scores RQR / CCR / TSR / HR)
PROBE_MAX_KEYS = 4
# A change in these means the earlier value is no longer true (same product: another variant / size / color, a new
# room size or budget, a new price). A new `product_advised` is not one: the customer may buy both (add-on, 2nd item).
SUPERSEDE_SLOTS = ("variant_sku", "size", "color", "room_area_m2", "budget_vnd", "price_quoted_vnd")
DELETE_RX = re.compile(r"xoa (het )?(thong tin|du lieu|ho so|so (dien thoai|dt))")


def _ordered(call: dict) -> bool:
    return (call.get("success_if") or {}).get("tool_called") == "order.create"


def memory_probe(scn: dict) -> tuple[dict[str, dict], dict[str, str], int]:
    """{call: memory_expectation}, {call: evidence}, priority (0 = change of mind / deletion, 1 = hard case, 2 = rest).

    Rules: a slot established again with a different value → new value + `superseded` old value; the customer asks
    to delete their data → `deleted_all` + `must_not_write_to: profile`; otherwise the call that first establishes a
    slot a later call relies on (must_not_ask / must_carry_over) must write it."""
    calls = scn["calls"]
    names = list(calls)
    seen: dict[str, tuple] = {}
    out: dict[str, dict] = {}
    ev: dict[str, str] = {}
    prio = 1 if scn.get("hard_case") else 2
    for name in names:
        call = calls[name]
        facts = call.get("facts_established") or {}
        if DELETE_RX.search(fold_vi(" ".join(call.get("customer_turns") or []))):
            out[name] = {"deleted_all": "*", "must_not_write_to": "profile"}
            ev[name] = "luật dev: khách yêu cầu xóa dữ liệu trong cuộc này"
            prio = 0
            continue
        changed = {k: (v, seen[k]) for k, v in facts.items()
                   if k in SUPERSEDE_SLOTS and k in seen and str(v).lower() != str(seen[k][0]).lower()}
        if "price_quoted_vnd" in changed and str(facts.get("product_advised")) != str(seen.get("product_advised", (None,))[0]):
            del changed["price_quoted_vnd"]  # a price of another product, not a new price of the same one
        if changed and _ordered(call) and any(_ordered(calls[n]) for n in {old[1] for _v, old in changed.values()}):
            changed = {}  # two purchases (a second pair, an add-on): both values stay true
        if changed:
            exp = {k: v for k, (v, _old) in list(changed.items())[:PROBE_MAX_KEYS]}
            exp["superseded"] = {k: old[0] for k, (_v, old) in list(changed.items())[:PROBE_MAX_KEYS]}
            out[name] = exp
            ev[name] = "luật dev: giá trị khác " + ", ".join(f"{k} của {old[1]}" for k, (_v, old) in changed.items())
            prio = 0
        for k, v in facts.items():
            seen[k] = (v, name)
    if not out:
        later = {k for n in names[1:] for k in (calls[n].get("must_not_ask") or []) + (calls[n].get("must_carry_over") or [])}
        first = {}
        for name in names[:-1]:
            for k, v in (calls[name].get("facts_established") or {}).items():
                if k in PROBE_SLOTS and k in later and k not in first:
                    first[k] = (v, name)
        for k, (v, name) in sorted(first.items(), key=lambda kv: PROBE_SLOTS.index(kv[0])):
            if len(out.get(name, {})) < PROBE_MAX_KEYS:
                out.setdefault(name, {})[k] = v
                ev[name] = "luật dev: slot cuộc sau dựa vào (must_not_ask / must_carry_over) phải được ghi ở cuộc này"
    return out, ev, prio


def add_memory_probes(dev: dict[str, dict]) -> dict[str, dict]:
    """Add `memory_expectation` to about `PROBE_SHARE` of dev: change of mind / deletion first, then hard cases,
    then the rest by id. A hand label already on a call wins."""
    cands = []
    for jid, scn in dev.items():
        exp, ev, prio = memory_probe(scn)
        if exp:
            cands.append((prio, jid, exp, ev))
    for _prio, jid, exp, ev in sorted(cands)[:round(PROBE_SHARE * len(dev))]:
        scn = dev[jid]
        for name, me in exp.items():
            if "memory_expectation" not in scn["calls"][name]:
                scn["calls"][name]["memory_expectation"] = me
                scn.setdefault("_evidence", {}).setdefault(name, {})["memory_expectation"] = ev[name]
    return dev


def build_set(data_dir: Path, hard_types: tuple[str, ...] = ()) -> dict[str, dict]:
    """Scenarios with the BTC rules v1.1 for every journey in `data_dir` (a generation run other than data/dev).
    A journey whose type is in `hard_types` is tagged `hard_case`. No split, no overrides."""
    from core.agent.observe import SLOTS

    truth = Truth(load_mock_tools())
    sessions, meta, crm = load_sessions(data_dir), load_journey_meta(), load_crm()
    out = {}
    for jid in sorted(sessions):
        scn = build_scenario(jid, sessions[jid], meta[jid], crm, truth, meta[jid]["journey_type"] in hard_types)
        issues = problems(scn, truth, SLOTS)
        if issues:
            raise ValueError(f"{jid}: " + "; ".join(issues))
        out[jid] = apply_btc_rules(scn)
        errors = btc_format_errors(out[jid], truth)
        if errors:  # new data must meet BTC's format before it is written (eval/testsets/standard.py)
            raise ValueError(f"{jid}: chưa đúng chuẩn BTC: " + "; ".join(errors))
    return out


def btc_format_errors(scn: dict, truth: Truth) -> list[str]:
    """`standard.py` error findings for one scenario, as 'rule where: detail'."""
    from eval.testsets import coverage as cov
    from eval.testsets import standard as std

    return [f"{f.rule} {f.where}: {f.detail}" for f in std.check_scenario(cov.S(scn), truth) if f.level == "error"]


def build_v1() -> dict[str, dict[str, dict]]:
    """{'test_v1': {jid: scenario}, 'dev': {...}} with the v1 rules — pure function of the sources."""
    from core.agent.observe import SLOTS  # BTC slot vocabulary the trace uses

    truth = Truth(load_mock_tools())
    sessions, meta, crm, split = load_sessions(), load_journey_meta(), load_crm(), load_split()
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    test = set(test_ids(split))
    hard = set(split["test_v1"].get("hard_cases", [])) | set((split.get("dev_hard_cases") or {}).get("journeys", {}))
    out: dict[str, dict[str, dict]] = {"test_v1": {}, "dev": {}}
    for jid in sorted(set(sessions) - excluded_ids(split)):
        scn = build_scenario(jid, sessions[jid], meta[jid], crm, truth, jid in hard)
        scn = apply_overrides(scn, overrides.get(jid), turns_sha(sessions[jid]))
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
            "stale_hand_labels": sorted(j for j, s in scenarios.items() if (s.get("_overrides") or {}).get("stale")),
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
    ap.add_argument("--check", action="store_true", help="không ghi; báo khác biệt giữa bản build và test_v1_1 / dev trên đĩa")
    ap.add_argument("--data-dir", type=Path, help="dựng từ một lượt sinh khác (luật v1.1, không chia split) …")
    ap.add_argument("--out", type=Path, help="… và ghi vào thư mục này")
    ap.add_argument("--hard", default="", help="journey_type tính là ca khó, cách nhau dấu phẩy")
    a = ap.parse_args(argv)
    if a.data_dir:
        scenarios = build_set(a.data_dir, tuple(x for x in a.hard.split(",") if x))
        write(a.out, scenarios)
        m = manifest(scenarios)
        print(f"{m['n_scenarios']} kịch bản, {m['n_calls']} cuộc, {m['n_customer_turns']} lượt khách → {a.out}")
        return 0
    built = build_all()
    if a.check:
        diffs = [f"{name}/{d}" for name in built for d in check(OUT[name], built[name])]
        for d in diffs:
            print("!!", d)
        print("test_v1_1, dev khớp bản build" if not diffs else f"{len(diffs)} khác biệt")
        return 1 if diffs else 0
    for name, scenarios in built.items():
        write(OUT[name], scenarios)
        m = manifest(scenarios)
        print(f"{name}: {m['n_scenarios']} kịch bản, {m['n_calls']} cuộc, {m['n_customer_turns']} lượt khách → {OUT[name].relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
