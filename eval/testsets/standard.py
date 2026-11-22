"""BTC labelling standard as code: rules a scenario must follow so our TSR predicts BTC's.

Each rule cites an official BTC source (scenario_format.md, Đề Phụ lục A.3, mock_tools, samples' labels), never
statistics of the 7 samples. `error` = outside the format or BTC would score the call differently; `info` = our own
convention, not confirmed with BTC.

    python -m eval.testsets.standard                      # BTC sample, test_v1, dev
    python -m eval.testsets.standard eval/testsets/public -v # one set, list every finding
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from eval.testsets.coverage import DEFAULT_SETS, S, call_dates, load

COD_RX = re.compile(r"\bcod\b|tra tien (khi|luc) nhan|thanh toan khi nhan|nhan (hang )?roi (tra|gui) tien|thu tien khi nhan|nhan hang (roi )?tra")
BANK_RX = re.compile(r"chuyen khoan|\bck\b")
RANGE_RX = re.compile(r"\d{1,2}\s*(h|gio)?\s*[-–]\s*\d{1,2}\s*(h|gio)|tam (sang|chieu|toi|trua)\b(?!\s*\d)|buoi (sang|chieu|toi)\b(?!\s*\d)")


@dataclass
class Finding:
    rule: str
    level: str  # error | warn
    where: str
    detail: str


RULES = {
    "R1": ("error", "Phụ lục A.3: success = schedule.callback đúng thời điểm khách nêu",
           "khách nêu giờ hẹn cụ thể mà cuộc không có success_if"),
    "R2": ("error", "SAMPLE-06: args_match có payment khi khách nói cách thanh toán",
           "khách nói cách thanh toán mà args_match order.create không có payment"),
    "R3": ("error", "SAMPLE-05 + mock_tools: price_vnd = giá còn hiệu lực ngày cuộc gọi",
           "args_match.price_vnd khác pricing.get_quote ngày đó"),
    "R4": ("error", "SAMPLE-06: customer_turns_asr là bản lỗi thật",
           "customer_turns_asr chép y hệt customer_turns"),
    "R8": ("error", "schemas/scenario_format.md (ground_truth_facts: sự thật để chấm HR) + mock_tools ngày cuộc gọi",
           "ground_truth_facts (price_vnd, in_stock, freeship, promo_<CODE>_active) khác mock BTC cho sản phẩm của cuộc"),
    "R9": ("error", "GIAI-DAP-MENTOR.md mục 4: chuyển máy đúng là Task Success khi khai báo đủ",
           "expected_outcome chuyen_may mà success_if không phải handoff.transfer + brief_must_contain"),
    "R10": ("error", "DIEU-CHINH-DE.md: kịch bản ↔ catalog nhất quán qua mock_tools (BTC kiểm bằng eval/validate_scenarios.py, "
            "gói public chưa có file này)",
            "SKU / mã khuyến mãi trong nhãn không có trong catalog, hoặc giờ hẹn trong nhãn bị mock dời (ngoài giờ LN-01)"),
    "F5": ("error", "Phụ lục A.3 (đề trang 12): mỗi kịch bản khai báo trước điều kiện thành công",
           "kịch bản không có cuộc nào có success_if (reference_eval bỏ khỏi mẫu số TSR)"),
    "F6": ("error", "Đề trang 6, Bộ test: mỗi kịch bản 2–3 cuộc, có kỳ vọng rõ ràng ở từng cuộc (Phụ lục B: expected_outcome / success_if)",
           "cuộc không có expected_outcome lẫn success_if"),
    "R5": ("info", "quy ước của nhóm, chưa xác nhận với BTC (reference_eval so callback_at tới phút)",
           "khách chỉ nói giờ dạng khoảng, nhãn lấy mốc đầu"),
    "F1": ("error", "schemas/scenario_format.md: expected_outcome hen_goi_lai / chot_don / chuyen_may / tu_choi",
           "expected_outcome ngoài 4 giá trị của BTC"),
    "F2": ("error", "schemas/scenario_format.md: các khóa success_if được hỗ trợ",
           "success_if có khóa reference_eval không đọc"),
    "F3": ("error", "schemas/scenario_format.md: customer_turns_asr + input_mode",
           "có customer_turns_asr mà thiếu input_mode"),
    "F4": ("error", "schemas/scenario_format.md: trường của call_n",
           "call có trường ngoài định dạng (trừ khóa bắt đầu bằng _)"),
}
OUTCOMES = {"hen_goi_lai", "chot_don", "chuyen_may", "tu_choi"}
SI_KEYS = {"tool_called", "args_match", "also_ordered", "total_match_vnd", "brief_must_contain", "must_say_any",
           "agent_must_say", "must_not_call_tools", "forbidden_claims", "trace_must_not_match", "max_agent_questions"}
CALL_KEYS = {"channel", "channel_identity", "call_date", "days_later", "customer_goal", "customer_turns",
             "customer_turns_asr", "input_mode", "seed_history", "facts_established", "must_carry_over", "must_not_ask",
             "success_if", "ground_truth_facts", "memory_expectation", "expected_outcome"}


def _stated_time(text: str):
    from eval.testsets.build_from_dev import stated_time
    return stated_time(text)


def _truth():
    from eval.testsets.build_from_dev import Truth, load_mock_tools
    return Truth(load_mock_tools())


def check_scenario(s: S, truth) -> list[Finding]:
    out: list[Finding] = []
    sid = s.raw["scenario_id"]
    dates = call_dates(s)
    address = None
    # BTC's mock keeps state over a scenario: a once-per-customer promo used on an order in call_n is gone after it.
    phone, used_before = s.raw.get("customer_phone"), set(truth.t._ONCE_USED)
    try:
        return _check_calls(s, truth, sid, dates, address, out, phone)
    finally:
        truth.t._ONCE_USED.clear()
        truth.t._ONCE_USED.update(used_before)


def _check_calls(s: S, truth, sid: str, dates: list[str], address, out: list[Finding], phone) -> list[Finding]:
    for i, (cid, c) in enumerate(s.calls):
        where = f"{sid}/{cid}"
        si, said = s.si(c), s.said(c)
        facts = c.get("facts_established") or {}
        if not c.get("expected_outcome") and not c.get("success_if"):
            out.append(Finding("F6", "error", where, "-"))
        if "expected_outcome" in c and c["expected_outcome"] not in OUTCOMES:
            out.append(Finding("F1", "error", where, repr(c["expected_outcome"])))
        if set(si) - SI_KEYS:
            out.append(Finding("F2", "error", where, ", ".join(sorted(set(si) - SI_KEYS))))
        if c.get("customer_turns_asr") and not c.get("input_mode"):
            out.append(Finding("F3", "error", where, "-"))
        extra = {k for k in c if not k.startswith("_")} - CALL_KEYS
        if extra:
            out.append(Finding("F4", "error", where, ", ".join(sorted(extra))))
        if facts.get("callback_at") and not si and _stated_time(" ".join(c.get("customer_turns") or [])):
            out.append(Finding("R1", "error", where, f"callback_at={facts['callback_at']}"))
        cb = s.args(c).get("callback_at") if si.get("tool_called") == "schedule.callback" else None
        if cb and RANGE_RX.search(said) and not re.search(r"(?<!\d)\d{1,2}\s*(h|gio)(?!\s*[-–])", said.replace(RANGE_RX.search(said).group(0), "")):
            out.append(Finding("R5", "info", where, f"nhãn {cb} lấy mốc đầu của '{RANGE_RX.search(said).group(0)}'"))
        if si.get("tool_called") == "order.create":
            args = s.args(c)
            if "payment" not in args and (COD_RX.search(said) or BANK_RX.search(said)):
                out.append(Finding("R2", "error", where, "COD" if COD_RX.search(said) else "bank"))
            sku, price = args.get("sku"), args.get("price_vnd")
            if sku and price and truth.known(sku):
                q = truth.quote(sku, dates[i], s.raw.get("customer_phone"))
                if not q.get("error") and q.get("final_price_vnd") != price:
                    out.append(Finding("R3", "error", where, f"{sku} nhãn {price} ≠ quote {q.get('final_price_vnd')} ngày {dates[i]}"))
        if c.get("expected_outcome") == "chuyen_may" and (si.get("tool_called") != "handoff.transfer"
                                                          or not si.get("brief_must_contain")):
            out.append(Finding("R9", "error", where, repr(si)))
        for detail in _catalog_errors(c, s.raw.get("customer_phone"), truth):
            out.append(Finding("R10", "error", where, detail))
        address = _address(facts) or address  # a delivery address said in an earlier call still holds
        for detail in _ground_truth_errors(c, dates[i], s.raw.get("customer_phone"), truth, address):
            out.append(Finding("R8", "error", where, detail))
        if si.get("tool_called") == "order.create":
            for sku in [s.args(c).get("sku"), *(si.get("also_ordered") or [])]:
                if sku and truth.known(sku):
                    for promo in truth.quote(sku, dates[i], phone).get("applied_promos", []):
                        cond = (truth.promos.get(promo["promo_code"]) or {}).get("conditions") or {}
                        if cond.get("once_per_customer"):
                            truth.t._ONCE_USED.add((phone, promo["promo_code"]))
        asr = c.get("customer_turns_asr")
        if asr and asr == c.get("customer_turns"):
            out.append(Finding("R4", "error", where, c.get("input_mode") or "-"))
    if not any(c.get("success_if") for _, c in s.calls):
        out.append(Finding("F5", "error", sid, "-"))
    return out


def _catalog_errors(c: dict, phone: str | None, truth) -> list[str]:
    """References in a call's labels that BTC's catalog / mock does not have (what validate_scenarios.py checks)."""
    facts, si = c.get("facts_established") or {}, c.get("success_if") or {}
    args = si.get("args_match") or {}
    skus = [facts.get("product_advised"), facts.get("variant_sku"), args.get("sku"), args.get("new_variant_sku"),
            *(si.get("also_ordered") or [])]
    out = [f"SKU {sku} không có trong catalog" for sku in skus if isinstance(sku, str) and not truth.known(sku)]
    codes = [facts.get("promo_code"), *(k[6:-7] for k in (c.get("ground_truth_facts") or {})
                                        if k.startswith("promo_") and k.endswith("_active") and k != "promo_active")]
    out += [f"mã khuyến mãi {code} không có" for code in codes if isinstance(code, str) and code not in truth.promos]
    at = args.get("callback_at") if si.get("tool_called") == "schedule.callback" else None
    if isinstance(at, str):
        moved = truth.t.schedule_callback(phone or "", at).get("moved_from")
        if moved:
            out.append(f"callback_at {at} ngoài giờ làm việc, mock dời lịch")
    return out


def _address(facts: dict) -> str | None:
    area = facts.get("delivery_area") if isinstance(facts.get("delivery_area"), dict) else {}
    return facts.get("address") or ", ".join(str(v) for v in area.values()) or None


def _ground_truth_errors(c: dict, on: str, phone: str | None, truth, address: str | None) -> list[str]:
    """ground_truth_facts that differ from BTC's mock for the call's product (variant first) on the call date.
    `address`: the delivery address known by this call (region promos and shipping depend on it)."""
    gt, facts = c.get("ground_truth_facts") or {}, c.get("facts_established") or {}
    sku = facts.get("variant_sku") or facts.get("product_advised")
    if not gt or not isinstance(sku, str) or not truth.known(sku):
        return []
    q, stock = truth.quote(sku, on, phone, address), truth.stock(sku, on)
    if q.get("error"):
        return []
    out = [f"{k} {gt[k]} ≠ {v} ({sku}, {on})" for k, v in (("price_vnd", q.get("final_price_vnd")),
           ("in_stock", stock.get("in_stock")), ("freeship", q.get("freeship"))) if k in gt and gt[k] != v]
    applied = {p["promo_code"] for p in q.get("applied_promos", [])}
    out += [f"{k}={v}, mock áp {sorted(applied)} ({sku}, {on})" for k, v in gt.items()
            if k.startswith("promo_") and k.endswith("_active") and k != "promo_active" and v != (k[6:-7] in applied)]
    return out


def check_set(scs: list[S], truth) -> list[Finding]:
    return [f for s in scs for f in check_scenario(s, truth)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dirs", nargs="*")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args()
    sets = {Path(d).name: Path(d) for d in a.dirs} if a.dirs else DEFAULT_SETS
    truth = _truth()
    for name, d in sets.items():
        scs = load(d)
        found = check_set(scs, truth)
        by_rule = Counter(f.rule for f in found)
        bad = {f.where.split("/")[0] for f in found if f.level == "error"}
        print(f"\n{name}: {len(scs)} kịch bản, {len(bad)} kịch bản có lỗi chuẩn (error)")
        for rule, (level, src, what) in RULES.items():
            if by_rule[rule]:
                print(f"  {rule} [{level}] ×{by_rule[rule]}: {what}  ({src})")
        if a.verbose:
            for f in found:
                print(f"    {f.rule} {f.where}: {f.detail}")


if __name__ == "__main__":
    main()
