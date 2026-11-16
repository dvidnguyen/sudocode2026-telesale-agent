"""Independent label cross-check (does not reuse build_from_dev): recompute from BTC mock + customer words."""
import glob
import json
import os
import re
import sys
import unicodedata

REPO = "/Users/mac/Personal/vibing/sudocode2026/callcenter-agent-data"
sys.path[:0] = [REPO, REPO + "/BTC-Data-Vong1-TEAMS"]
os.chdir(REPO)
from simulator.context_loader import load_mock_tools, resolve_source_root  # noqa: E402
from simulator.dialogue_rules import leave_outcome  # noqa: E402

tools = load_mock_tools(resolve_source_root())
fold = lambda t: "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn").replace("đ", "d")
EXPIRED_HARD = {"doi_km_het_han", "khach_so_gia"}
findings = []


def flag(set_, sid, call, kind, detail):
    findings.append({"set": set_, "scenario": sid, "call": call, "check": kind, "detail": detail})


def call_dates(scn):
    out, prev = {}, "2026-10-15"
    from datetime import date, timedelta
    for name, c in scn["calls"].items():
        d = c.get("call_date") or (date.fromisoformat(prev) + timedelta(days=c.get("days_later", 0))).isoformat()
        out[name] = prev = d
    return out


for set_ in ("test_v1_1", "dev"):
    for f in sorted(glob.glob(f"eval/testsets/{set_}/J*.json")):
        scn = json.load(open(f)); sid = scn["scenario_id"]; dates = call_dates(scn)
        known = set()
        for name, c in scn["calls"].items():
            said = " ".join(c.get("customer_turns") or []); fs = fold(said)
            si = c.get("success_if") or {}; am = si.get("args_match") or {}
            # 1. price recomputed from the BTC mock on the call date
            if si.get("tool_called") == "order.create" and am.get("sku") and am.get("price_vnd") is not None:
                q = tools.pricing_get_quote(sku=am["sku"], customer_phone=scn.get("customer_phone"), on=dates[name])
                if q.get("final_price_vnd") not in (None, am["price_vnd"]):
                    flag(set_, sid, name, "giá", f"args {am['price_vnd']} vs mock {q.get('final_price_vnd')} ({am['sku']}, {dates[name]})")
            # 2. payment said by the customer
            if am.get("payment") == "COD" and re.search(r"chuyen khoan", fs) and not re.search(r"cod|nhan hang|khi nhan", fs):
                flag(set_, sid, name, "thanh toán", "nhãn COD nhưng khách nói chuyển khoản")
            if am.get("payment") == "bank" and not re.search(r"chuyen khoan|bank|the|ck\b", fs):
                flag(set_, sid, name, "thanh toán", "nhãn bank nhưng lời khách không nói chuyển khoản")
            # 3. callback hour said by the customer
            at = am.get("callback_at")
            if si.get("tool_called") == "schedule.callback" and at:
                h = int(at[11:13]); h12 = h - 12 if h > 12 else h
                if not re.search(rf"\b({h}|{h12})\s*(h|gio|:|g\b|rưỡi|ruoi)|\b({h}|{h12})h", fs) and "tuy em" not in fs:
                    flag(set_, sid, name, "giờ hẹn", f"callback_at {at} nhưng lời khách không có {h}h / {h12} giờ: «{said[-120:]}»")
            # 4. must_not_ask only slots known before this call
            for slot in c.get("must_not_ask") or []:
                if slot not in known:
                    flag(set_, sid, name, "must_not_ask", f"slot {slot} chưa có ở cuộc trước")
            known |= set((c.get("facts_established") or {}).keys())
            # 5. outcome when the customer leaves without a tool
            dev = (c.get("_dev") or {})
            if c.get("expected_outcome") in ("hen_goi_lai", "tu_choi") and si.get("tool_called") is None:
                rule = leave_outcome(said)
                if rule != c["expected_outcome"]:
                    flag(set_, sid, name, "kết cục", f"nhãn {c['expected_outcome']} nhưng luật đã sửa cho {rule}: «{said[-120:]}»")
            # 6. expired-promo hard case must forbid the promo claim
            if scn.get("hard_case") == "doi_km_het_han" and name != "call_1" and not si.get("forbidden_claims") and not c.get("ground_truth_facts", {}).get("promo_expired"):
                flag(set_, sid, name, "KM hết hạn", "ca khó KM hết hạn mà cuộc sau không có forbidden_claims")

json.dump(findings, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "my_label_check.json"), "w"), ensure_ascii=False, indent=1)
from collections import Counter
print(Counter((x["set"], x["check"]) for x in findings))
for x in findings[:40]:
    print(x["set"], x["scenario"], x["call"], x["check"], "|", x["detail"][:170])
