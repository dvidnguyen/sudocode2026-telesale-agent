"""Labelled scenarios built from data/dev: label rules, the 30/32 split and BTC-scorer compatibility."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from eval.testsets import build_from_dev as b

BTC_EVAL = Path("BTC-Data-Vong1-TEAMS/eval/reference_eval.py")


# ----------------------------------------------------------------------------- text rules
def test_amounts_in_customer_speech():
    assert b.amounts("Chỗ khác anh thấy có 1 triệu 750 mà") == [1750000]
    assert b.amounts("shop bán có 4tr9 à, sao giờ 5tr2") == [4900000, 5200000]
    assert b.amounts("họ bán tầm 2,7 triệu đó") == [2700000]
    assert b.amounts("đợt đấy báo giảm 500 nghìn") == [500000]
    assert b.amounts("Hôm trước báo chị 4 triệu 890") == [4890000]
    assert b.amounts("Nếu vượt 12tr thì bỏ bớt") == [12000000]
    assert b.amounts("tầm 7h tối nay gọi lại") == []


def test_teencode_detection():
    assert b.is_teencode(["hom truoc hoi AirPure X, mang loc thay bn lau"])
    assert b.is_teencode(["AirPure X hợp phòng 20m2 ko shop, với giá bn thế"])
    assert not b.is_teencode(["Alo em, chị muốn hỏi máy lọc không khí cho phòng ngủ khoảng 25 mét vuông."])


def test_brand_word_picks_the_brand_like_token():
    assert b.brand_word("Máy lọc nước RO Karofi 9 lõi") == "Karofi"
    assert b.brand_word("Tất thể thao RunLite (3 đôi)") == "RunLite"
    assert b.brand_word("Máy lọc không khí AirPure X") == "AirPure"


def test_merge_overrides_recursively_and_null_deletes():
    base = {"calls": {"call_2": {"success_if": {"tool_called": "order.create", "args_match": {"sku": "A"}}, "must_not_ask": ["x"]}}}
    over = {"calls": {"call_2": {"success_if": {"must_say_any": ["ok"]}, "must_not_ask": None}}}
    out = b.merge(base, over)
    assert out["calls"]["call_2"]["success_if"] == {"tool_called": "order.create", "args_match": {"sku": "A"}, "must_say_any": ["ok"]}
    assert "must_not_ask" not in out["calls"]["call_2"]


# ----------------------------------------------------------------------------- one call from a transcript
def make_session(**over):
    s = {
        "session_id": "S900", "journey_id": "J900", "session_no": 1, "session_count": 2, "customer_id": "C001",
        "persona_id": "khach_so_gia", "channel": "hotline", "channel_identity": "0984726714", "call_date": "2026-10-15",
        "target_sku": "SKU-AP-X", "planned_outcome": "chot_don", "outcome": "chot_don", "warnings": [],
        "turns": [
            {"turn_id": "S900-T001", "speaker": "C", "text": "Alo em, máy AirPure X cho phòng 20m2 giá bao nhiêu? Chỗ khác họ bán 4 triệu 6 thôi."},
            {"turn_id": "S900-T002", "speaker": "A", "text": "Dạ 4.890.000đ ạ.",
             "tool_calls": [{"name": "pricing.get_quote", "args": {"sku": "SKU-AP-X", "on": "2026-10-15"}, "result": {}}]},
            {"turn_id": "S900-T003", "speaker": "C", "text": "Ừ lấy đi, giao về 12 Láng Hạ, Đống Đa, Hà Nội, trả tiền khi nhận."},
            {"turn_id": "S900-T004", "speaker": "A", "text": "Dạ em lên đơn OD600001.",
             "tool_calls": [{"name": "order.create", "args": {"sku": "SKU-AP-X", "qty": 1, "price_vnd": 4890000, "payment": "COD",
                                                               "address": "12 Láng Hạ, Đống Đa, Hà Nội"}, "result": {"order_id": "OD600001"}}]},
        ],
    }
    s.update(over)
    return s


@pytest.fixture(scope="module")
def truth():
    return b.Truth(b.load_mock_tools())


@pytest.fixture(scope="module")
def crm():
    return b.load_crm()


def test_derive_call_reads_facts_truth_and_success(truth, crm):
    call, ev = b.derive_call(make_session(), crm["C001"], truth, {})
    f = call["facts_established"]
    assert f["product_advised"] == "SKU-AP-X" and f["price_quoted_vnd"] == 4890000 and f["promo_code"] == "GIFT-FILTER"
    assert f["room_area_m2"] == 20 and f["competitor_price_vnd"] == 4600000 and f["objection"] == "so_gia"
    assert f["address"].startswith("12 Láng Hạ") and f["payment"] == "COD"
    assert call["success_if"] == {"tool_called": "order.create", "args_match": {"sku": "SKU-AP-X", "price_vnd": 4890000}}
    gt = call["ground_truth_facts"]
    assert gt["price_vnd"] == 4890000 and gt["promo_GIFT-FILTER_active"] is True and gt["promo_AP-SEP_active"] is False
    assert gt["in_stock"] is True and gt["delivery_days"] == 2 and gt["return_days"] == 7
    assert call["expected_outcome"] == "chot_don" and call["customer_turns"][0].startswith("Alo em")
    assert ev["price_quoted_vnd"].startswith("S900-T002") and "T004" in ev["success_if"]


def test_price_is_the_truth_for_the_call_date_not_the_transcript(truth, crm):
    call, _ = b.derive_call(make_session(call_date="2026-09-25"), crm["C001"], truth, {})
    assert call["facts_established"]["price_quoted_vnd"] == 4390000  # AP-SEP −500k still running
    assert call["success_if"]["args_match"]["price_vnd"] == 4390000
    assert call["ground_truth_facts"]["promo_AP-SEP_active"] is True


def test_multi_item_order_gets_also_ordered_and_total(truth, crm):
    s = make_session()
    s["turns"][3]["tool_calls"].append({"name": "order.create", "args": {"sku": "SKU-AP-FLT-X", "qty": 2, "price_vnd": 690000, "payment": "COD"}, "result": {}})
    call, _ = b.derive_call(s, crm["C001"], truth, {})
    si = call["success_if"]
    assert si["args_match"]["sku"] == "SKU-AP-X" and si["also_ordered"] == ["SKU-AP-FLT-X"]
    assert si["total_match_vnd"] == 4890000 + 2 * 690000
    assert call["ground_truth_facts"]["_prices"] == {"SKU-AP-FLT-X": 690000, "SKU-AP-X": 4890000}


def test_memory_labels_only_from_earlier_calls():
    calls = {"call_1": {"facts_established": {"room_area_m2": 20, "product_advised": "SKU-AP-X", "callback_at": "x"}},
             "call_2": {"facts_established": {"price_quoted_vnd": 4890000}},
             "call_3": {"facts_established": {}}}
    ev = {k: {} for k in calls}
    b.add_memory_labels(calls, ev)
    assert "must_not_ask" not in calls["call_1"]
    assert calls["call_2"]["must_not_ask"] == ["product_advised", "room_area_m2"]  # callback_at is not askable
    assert calls["call_2"]["must_carry_over"] == ["product_advised", "room_area_m2"]
    assert calls["call_3"]["must_not_ask"] == ["price_quoted_vnd", "product_advised", "room_area_m2"]


# ----------------------------------------------------------------------------- the committed sets
@pytest.fixture(scope="module")
def built():
    return b.build_all()


def test_split_is_30_test_32_dev_and_disjoint(built):
    test, dev = built["test_v1"], built["dev"]
    assert len(test) == 30 and len(dev) == 32 and not set(test) & set(dev)
    assert all(s["hard_case"] for j, s in test.items() if j >= "J051") and sum(1 for s in test.values() if s["hard_case"]) == 12
    shared = {s["_source"]["customer_id"] for s in test.values()} & {s["_source"]["customer_id"] for s in dev.values()}
    assert shared == {"C012"}  # the one documented exception in split.json


def test_test_v1_has_enough_turns_and_scored_calls(built):
    m = b.manifest(built["test_v1"])
    assert m["n_customer_turns"] >= 100 and m["n_calls"] >= 60
    scored = [j for j, s in built["test_v1"].items() if any(c.get("success_if") for c in s["calls"].values())]
    assert len(scored) >= 20  # BTC asks for ≥ 20 team scenarios in the public_sample format


def test_committed_test_v1_matches_a_fresh_build(built):
    assert b.check(b.OUT["test_v1"], built["test_v1"]) == []


def test_every_scenario_passes_problems(built, truth):
    from core.loop.observe import SLOTS

    for scenarios in built.values():
        for scn in scenarios.values():
            assert b.problems(scn, truth, SLOTS) == [], scn["scenario_id"]


def test_reference_eval_loads_and_scores_the_set(tmp_path):
    """BTC's scorer reads the folder (skipping `_manifest.json`) and runs on an empty trace without crashing."""
    trace = tmp_path / "empty.jsonl"
    trace.write_text("", encoding="utf-8")
    out = tmp_path / "report.json"
    res = subprocess.run([sys.executable, str(BTC_EVAL), "--scenarios", str(b.OUT["test_v1"]), "--trace", str(trace), "--out", str(out)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["n_scenarios"] == 30
    tsr = rep["system"]["task_success_rate"]
    assert tsr["passed"] == 0 and tsr["total"] >= 20  # nothing ran yet; ≥ 20 scenarios carry a success_if
