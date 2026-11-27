"""Entities for BTC's hypotheses.json: rules (core.speech.entities) + one LLM call per dialogue for the keys rules lack.

    PYTHONPATH=. python -m eval.runners.asr_entities score --set team          # regression on the team set (old keys)
    PYTHONPATH=. python -m eval.runners.asr_entities score --set btc [--oracle] # D01–D04, ASR text or ground-truth text
    PYTHONPATH=. python -m eval.runners.asr_entities write --out <dir>          # <dir>/hypotheses.json + ground_truth.json

Rules keep phone, order_id, room_area_m2, payment, sku, date, time. The LLM reads the ITN transcript and names every
key in KEYS (BTC vocabulary: test_set facts + asr ground_truth key names, no D01–D04 values or examples). Code then
coerces types and drops any money value ITN did not find (0 = "free" is allowed) and any SKU not in the catalog.
One value per key in the output: BTC compares str(value), and any value in a ground-truth list counts.
Eval-side for now (agent runs import nothing here); move into core/speech once the harness rounds are done.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BTC_GT = ROOT / "BTC-Data-Vong1-TEAMS" / "asr" / "ground_truth.json"
PRODUCTS = ROOT / "BTC-Data-Vong1-TEAMS" / "catalog" / "products.json"
TEAM_GT = ROOT / "data" / "asr_team" / "noise_eval" / "ground_truth.json"  # clean + noisy (__n) entries
TEAM_RUN = ROOT / "data" / "asr_team" / "noise_eval" / "runs" / "core-whisper-cpp-split" / "results.json"
BTC_HYP = ROOT / "data" / "asr_btc" / "hypotheses.json"
CACHE = ROOT / "eval" / "runs" / "2026-11-28-asr-entities" / "llm_cache.jsonl"
PROVIDER, MODEL = "openai", "gpt-4.1-mini"
REFERENCE_DATE = "2026-10-15"

# key -> (type, meaning). Types: money (int VND), int, phone, order_id, sku, date (ISO), bool, slug, code, text.
KEYS: dict[str, tuple[str, str]] = {
    "price_vnd": ("money", "price the agent quotes for a product (each model quoted, in order)"),
    "list_price_vnd": ("money", "list price before a discount, when a discounted price is also said"),
    "total_vnd": ("money", "order total"),
    "budget_vnd": ("money", "the customer's budget"),
    "competitor_price_vnd": ("money", "price the customer says another shop sells at"),
    "min_free_ship_vnd": ("money", "order value from which delivery is free"),
    "bulky_fee_vnd": ("money", "surcharge for bulky goods or far delivery"),
    "exchange_fee_vnd": ("money", "fee to exchange or return an item; 0 when said to be free"),
    "room_area_m2": ("int", "room area in square metres"),
    "delivery_days": ("int", "days until delivery"),
    "return_days": ("int", "days allowed to return or exchange"),
    "warranty_months": ("int", "warranty length in months (3 years = 36)"),
    "size": ("int", "shoe or clothing size when only one is mentioned"),
    "size_old": ("int", "size the customer has now and wants to change"),
    "size_new": ("int", "size the customer wants instead"),
    "phone": ("phone", "phone number"),
    "order_id": ("order_id", "order code like OD123456"),
    "sku": ("sku", "products named in the call, catalog SKU, in order of mention"),
    "promo_code": ("code", "promotion code"),
    "promo_expiry": ("date", "date the promotion ends"),
    "restock_date": ("date", "date the item is back in stock"),
    "payment": ("code", "payment method; cash on delivery is COD"),
    "has_children": ("bool", "the customer has small children at home"),
    "in_stock": ("bool", "the agent says the item or size is available"),
    "color": ("slug", "product colour, lowercase without diacritics, e.g. trang, xanh"),
    "blocker": ("slug", "why the customer does not buy now, lowercase without diacritics, e.g. can hoi vo, so sanh gia"),
    "address": ("text", "delivery address"),
}

SYSTEM = """You extract facts from a Vietnamese sales call transcript produced by speech recognition (it has typos;
numbers are already written as digits). Return one JSON object. Keys you may use, with their meaning:
{keys}

Rules:
- Only facts said in this call. Never guess, never compute a value that was not said (except unit conversion asked
  above). Leave a key out when it is not mentioned.
- Money: integer VND copied from a number in the transcript. Each amount goes to the key that matches its role.
- A key mentioned several times with different values: a list in order of mention. Otherwise a single value.
- sku: pick from the catalog below by product name; names may be misspelled by speech recognition.
- Dates: YYYY-MM-DD; the call is on {date} ({weekday}), resolve relative days from it.
- Booleans: true / false.

Catalog (sku: name):
{catalog}"""

EXAMPLE_IN = ("Chị muốn mua máy hút bụi cho căn hộ 60m2, tầm 3 triệu thôi. Dạ mẫu VacuMax giá 3.200.000đ, "
              "bảo hành 2 năm, đơn trên 1.000.000đ miễn phí giao ạ.")
EXAMPLE_OUT = {"room_area_m2": 60, "budget_vnd": 3000000, "price_vnd": 3200000, "warranty_months": 24,
               "min_free_ship_vnd": 1000000}  # synthetic, not from any scored dialogue


def strip_marks(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def catalog() -> dict[str, str]:
    """Base SKU -> product name."""
    return {p["sku"]: p["name"] for p in json.loads(PRODUCTS.read_text(encoding="utf-8"))["products"]}


def coerce(key: str, value, money: set[int], phones: set[str], orders: set[str], skus: set[str]):
    """value in BTC's form, or None when it fails the type or the ITN / catalog check."""
    kind = KEYS[key][0]
    try:
        if kind == "money":
            v = int(float(str(value).replace(".", "").replace(",", "").replace("đ", "")))
            return v if v in money or v == 0 else None
        if kind == "int":
            return int(float(value))
        if kind == "phone":
            v = re.sub(r"\D", "", str(value))
            v = "0" + v[2:] if v.startswith("84") else v
            return v if v in phones else None
        if kind == "order_id":
            v = re.sub(r"\s", "", str(value)).upper()
            return v if v in orders else None
        if kind == "sku":
            v = str(value).strip().upper()
            return v if v in skus else None
        if kind == "bool":
            if isinstance(value, bool):
                return value
            return {"true": True, "false": False}.get(str(value).strip().lower())
        if kind == "date":
            return str(value) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)) else None
        if kind == "slug":
            v = re.sub(r"[^a-z0-9 ]", " ", strip_marks(str(value)).lower())
            return re.sub(r"\s+", " ", v).strip() or None
        if kind == "code":
            return str(value).strip().upper() or None
        return str(value).strip() or None
    except (TypeError, ValueError):
        return None


def _cache() -> dict[str, dict]:
    if not CACHE.exists():
        return {}
    return {r["prompt_sha256"]: r["out"] for r in map(json.loads, CACHE.read_text(encoding="utf-8").splitlines()) if r}


def ask_llm(written: str, call_date: str, model_name: str = MODEL) -> dict:
    """Raw JSON the LLM returns for one transcript (cached by model + prompt + text)."""
    from datetime import date

    from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

    from core.llm.factory import build_model

    weekday = ["thứ hai", "thứ ba", "thứ tư", "thứ năm", "thứ sáu", "thứ bảy", "chủ nhật"][date.fromisoformat(call_date).weekday()]
    system = SYSTEM.format(keys="\n".join(f"- {k} ({t}): {m}" for k, (t, m) in KEYS.items()), date=call_date,
                           weekday=weekday, catalog="\n".join(f"{s}: {n}" for s, n in catalog().items()))
    key = hashlib.sha256(json.dumps([PROVIDER, model_name, system, written], ensure_ascii=False).encode()).hexdigest()
    cache = _cache()
    if key in cache:
        return cache[key]
    llm = build_model(PROVIDER, model_name).bind(response_format={"type": "json_object"})
    msgs = [SystemMessage(system), HumanMessage(EXAMPLE_IN), AIMessage(json.dumps(EXAMPLE_OUT)), HumanMessage(written)]
    out = json.loads(llm.invoke(msgs).content)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with CACHE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"prompt_sha256": key, "model": f"{PROVIDER}/{model_name}", "out": out}, ensure_ascii=False) + "\n")
    return out


def rule_entities(written: str, call_date: str, term_skus: dict[str, str]) -> dict[str, list]:
    from core.speech.entities import extract_entities

    return {k: (v if isinstance(v, list) else [v]) for k, v in extract_entities(written, call_date, term_skus).items()}


def entities(raw_text: str, call_date: str, term_skus: dict[str, str], use_llm: bool = True) -> dict:
    """{key: one value} for hypotheses.json from raw (or spoken-form) ASR text."""
    from core.speech.itn import itn
    from core.speech.tn import normalize

    written = itn(raw_text)
    rules = rule_entities(written, call_date, term_skus)
    if not use_llm:
        return {k: v[0] for k, v in rules.items()}
    spans = normalize(written, "bac").spans
    money = {int(s.value) for s in spans if s.kind == "money"}
    phones = {str(s.value).replace("+84", "0") for s in spans if s.kind == "phone"}
    orders = {str(s.value) for s in spans if s.kind == "order_id"}
    out: dict[str, list] = {}
    for k, v in ask_llm(written, call_date).items():
        if k not in KEYS:
            continue
        vals = [c for c in (coerce(k, x, money, phones, orders, set(catalog())) for x in (v if isinstance(v, list) else [v]))
                if c is not None]
        if vals:
            out[k] = vals
    rules.pop("price_vnd", None) if "price_vnd" in out else None  # rules call every amount a price
    merged = {**out, **rules}  # rules win where they have a value (phone, order_id, area, payment, sku, date, time)
    return {k: v[0] for k, v in merged.items()}


def btc_match(gt: dict, hyp: dict) -> list[tuple[str, bool]]:
    """(key, hit) per ground-truth key, BTC's rule: str(hyp) equals any ground-truth value."""
    out = []
    for k, v in gt.items():
        vals = v if isinstance(v, list) else [v]
        out.append((k, any(str(hyp.get(k)) == str(x) for x in vals)))
    return out


def load_set(name: str, oracle: bool) -> list[tuple[str, str, str, dict]]:
    """[(entry, raw text, call date, ground-truth entities)]."""
    from eval.runners.score_asr import _call_date

    if name == "btc":
        gt = json.loads(BTC_GT.read_text(encoding="utf-8"))
        hyp = json.loads(BTC_HYP.read_text(encoding="utf-8"))
        return [(d["id"], d["full_text"] if oracle else hyp[d["id"]]["text"], gt["reference_date"], d["entities"])
                for d in gt["dialogues"] if oracle or d["id"] in hyp]
    gt = {d["id"]: d for d in json.loads(TEAM_GT.read_text(encoding="utf-8"))["dialogues"]}
    runs = json.loads(TEAM_RUN.read_text(encoding="utf-8"))
    rows = []
    for e, r in sorted(runs.items()):
        if e in gt and not e.startswith("D"):  # D01–D04 stay test-only
            text = gt[e]["full_text"] if oracle else r["text"]
            rows.append((e, text, _call_date(e.split("__")[0]), gt[e]["entities"]))
    return rows if not oracle else [r for r in rows if "__" not in r[0]]


MONEY_PHONE = {k for k, (t, _) in KEYS.items() if t in ("money", "phone")}


def score(name: str, oracle: bool) -> dict:
    from simulator.audio.ground_truth import sku_by_term

    term_skus = sku_by_term()
    report: dict = {"set": name, "oracle": oracle, "model": f"{PROVIDER}/{MODEL}", "per_entry": {}}
    tallies = {m: {"all": [0, 0], "money_phone": [0, 0], "keys": {}} for m in ("rules", "llm")}
    for e, text, call_date, gt in load_set(name, oracle):
        row = {}
        for m in ("rules", "llm"):
            hyp = entities(text, call_date, term_skus, use_llm=(m == "llm"))
            hits = btc_match(gt, hyp)
            t = tallies[m]
            for k, ok in hits:
                t["all"][0] += ok
                t["all"][1] += 1
                t["keys"].setdefault(k, [0, 0])
                t["keys"][k][0] += ok
                t["keys"][k][1] += 1
                if k in MONEY_PHONE:
                    t["money_phone"][0] += ok
                    t["money_phone"][1] += 1
            row[m] = {"entities": hyp, "miss": [k for k, ok in hits if not ok]}
        report["per_entry"][e] = row
    report["summary"] = tallies
    return report


def show(report: dict) -> None:
    print(f"set {report['set']}{' (ground-truth text)' if report['oracle'] else ''}, LLM {report['model']}")
    for m, t in report["summary"].items():
        a, mp = t["all"], t["money_phone"]
        print(f"  {m:5s} all {a[0]}/{a[1]} ({100 * a[0] / max(a[1], 1):.1f}%)  money+phone {mp[0]}/{mp[1]}")
    keys = sorted(report["summary"]["rules"]["keys"])
    for k in keys:
        r, lm = report["summary"]["rules"]["keys"][k], report["summary"]["llm"]["keys"][k]
        print(f"    {k:22s} rules {r[0]}/{r[1]}  llm {lm[0]}/{lm[1]}")


def write(out_dir: Path) -> None:
    """hypotheses.json (ASR text, new entities) + a copy of BTC's ground_truth.json, for reference_eval --asr."""
    from simulator.audio.ground_truth import sku_by_term

    term_skus = sku_by_term()
    gt = json.loads(BTC_GT.read_text(encoding="utf-8"))
    hyp = json.loads(BTC_HYP.read_text(encoding="utf-8"))
    out = {i: {"text": h["text"], "entities": entities(h["text"], gt["reference_date"], term_skus)} for i, h in hyp.items()}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "hypotheses.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out_dir / "ground_truth.json").write_text(BTC_GT.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"→ {out_dir / 'hypotheses.json'}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("score")
    s.add_argument("--set", choices=["team", "btc"], default="team")
    s.add_argument("--oracle", action="store_true", help="use the ground-truth text instead of ASR output")
    s.add_argument("--out", type=Path, help="write the full report JSON here")
    w = sub.add_parser("write")
    w.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    if a.cmd == "write":
        write(a.out)
        return
    report = score(a.set, a.oracle)
    show(report)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
