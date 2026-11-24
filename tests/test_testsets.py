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


def test_memory_probe_supersedes_a_changed_size_but_not_a_second_purchase():
    size = {"calls": {"call_1": {"facts_established": {"variant_sku": "SKU-SN-CAS-41-TRANG", "size": 41}},
                      "call_2": {"facts_established": {"variant_sku": "SKU-SN-CAS-42-TRANG", "size": 42},
                                 "success_if": {"tool_called": "order.update"}}}}
    exp, _ev, prio = b.memory_probe(size)
    assert prio == 0 and exp["call_2"]["superseded"] == {"variant_sku": "SKU-SN-CAS-41-TRANG", "size": 41}
    second = {"calls": {"call_1": {"facts_established": {"variant_sku": "SKU-SN-RUN2-42-DEN"}, "success_if": {"tool_called": "order.create"}},
                        "call_2": {"facts_established": {"variant_sku": "SKU-SN-RUN2-38-TRANG"}, "success_if": {"tool_called": "order.create"}}}}
    assert not any("superseded" in me for me in b.memory_probe(second)[0].values())
    addon = {"calls": {"call_1": {"facts_established": {"product_advised": "SKU-AP-PRO", "price_quoted_vnd": 7690000}},
                       "call_2": {"facts_established": {"product_advised": "SKU-AP-FLT-P", "price_quoted_vnd": 990000}}}}
    assert not any("superseded" in me for me in b.memory_probe(addon)[0].values())


def test_memory_probe_deletion_and_write():
    gone = {"calls": {"call_1": {"facts_established": {}, "customer_turns": ["Em xóa thông tin của chị đi nhé"]}}}
    assert b.memory_probe(gone)[0] == {"call_1": {"deleted_all": "*", "must_not_write_to": "profile"}}
    write = {"calls": {"call_1": {"facts_established": {"room_area_m2": 25, "address": "x"}},
                       "call_2": {"facts_established": {}, "must_not_ask": ["room_area_m2", "address"]}}}
    assert b.memory_probe(write)[0] == {"call_1": {"room_area_m2": 25}}  # PII (address) is not probed


# ----------------------------------------------------------------------------- the committed sets
@pytest.fixture(scope="module")
def built():
    return b.build_all()


def test_split_is_30_test_32_dev_minus_excluded_and_disjoint(built):
    test, dev = built["test_v1_1"], built["dev"]
    # J032, J036 were test journeys; J004, J012, J013, J019, J023, J048 dev ones (loop fix 2026-11-15);
    # J063, J072, J075 dev hard cases generated for M2 that failed (J064–J071, J073, J074 joined dev)
    assert b.excluded_ids(b.load_split()) == {"J004", "J012", "J013", "J019", "J023", "J032", "J036", "J048",
                                              "J063", "J072", "J075"}
    # test v2 (2026-11-16): + J104, J109, J111 (test-side customers) and harder variants J132–J141 (J138 not approved)
    assert len(test) == 40 and len(dev) == 114 and not set(test) & set(dev)
    assert all(s["hard_case"] for j, s in test.items() if "J051" <= j <= "J062")
    assert sum(1 for s in test.values() if s["hard_case"]) == 22
    probed = [j for j, s in dev.items() if any("memory_expectation" in c for c in s["calls"].values())]
    assert len(probed) == 32  # memory probes on ~28 % of dev (+ J035 shared phone 2026-11-24); test set keeps BTC format
    assert sum(1 for s in test.values() for c in s["calls"].values() if "memory_expectation" in c) == 4  # hand labels
    shared = {s["_source"]["customer_id"] for s in test.values()} & {s["_source"]["customer_id"] for s in dev.values()}
    # split.json exceptions: dev hard cases J074 (C016), J067 (C040); public J138 (C039) was approved for the public
    # set on 2026-11-21 while J039/J053 stay in the test set — a known cross-set customer reuse, see split.json.
    assert shared == {"C016", "C039", "C040"}


def test_test_v1_has_enough_turns_and_scored_calls(built):
    m = b.manifest(built["test_v1_1"])
    assert m["n_customer_turns"] >= 100 and m["n_calls"] >= 60
    scored = [j for j, s in built["test_v1_1"].items() if any(c.get("success_if") for c in s["calls"].values())]
    assert len(scored) >= 20  # BTC asks for ≥ 20 team scenarios in the public_sample format


def test_committed_sets_match_a_fresh_build(built):
    for name in ("test_v1_1", "dev"):
        assert b.check(b.OUT[name], built[name]) == [], name


def test_every_scenario_passes_problems(built, truth):
    from core.agent.observe import SLOTS

    for scenarios in built.values():
        for scn in scenarios.values():
            assert b.problems(scn, truth, SLOTS) == [], scn["scenario_id"]


def test_reference_eval_loads_and_scores_the_set(tmp_path):
    """BTC's scorer reads the folder (skipping `_manifest.json`) and runs on an empty trace without crashing."""
    trace = tmp_path / "empty.jsonl"
    trace.write_text("", encoding="utf-8")
    out = tmp_path / "report.json"
    res = subprocess.run([sys.executable, str(BTC_EVAL), "--scenarios", str(b.OUT["test_v1_1"]), "--trace", str(trace), "--out", str(out)],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stderr
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["n_scenarios"] == 40  # 30 minus J032, J036 + 12 test v2 journeys
    tsr = rep["system"]["task_success_rate"]
    assert tsr["passed"] == 0 and tsr["total"] >= 20  # nothing ran yet; ≥ 20 scenarios carry a success_if


# ----------------------------------------------------------------------------- case-type coverage
def test_coverage_detects_btc_sample_case_types():
    from eval.testsets import coverage as cov

    hits = cov.coverage(cov.load(Path("BTC-Data-Vong1-TEAMS/test_set/public_sample")))
    assert "SAMPLE-06" in hits["A14"]  # real ASR transcript
    assert "SAMPLE-06" in hits["A30"]  # payment COD checked
    assert "SAMPLE-07" in hits["A25"]  # old policy
    assert "SAMPLE-01" in hits["A01"]  # product only in memory
    assert "SAMPLE-03" in hits["B01"]  # exchange size
    assert not hits["A19"]  # "ai" (who) is not "AI"
    assert len({c.id for c in cov.CASES}) == len(cov.CASES)


def test_standard_passes_btc_samples_and_flags_loose_labels():
    from eval.testsets import coverage as cov
    from eval.testsets import standard as std

    truth = std._truth()
    assert not [f for f in std.check_set(cov.load(Path("BTC-Data-Vong1-TEAMS/test_set/public_sample")), truth)
                if f.level == "error"]
    loose = cov.S({"scenario_id": "X", "customer_phone": "0984726714", "calls": {
        "call_1": {"customer_turns": ["Mai 3h chiều gọi chị nhé"], "facts_established": {"callback_at": "2026-10-16T15:00"}},
        "call_2": {"customer_turns": ["Ừ lên đơn, chị trả tiền khi nhận hàng"], "expected_outcome": "khac",
                   "success_if": {"tool_called": "order.create", "args_match": {"sku": "SKU-AP-Y", "price_vnd": 5200000}}},
        "call_3": {"customer_turns": ["Thứ hai 9h gọi lại chị"], "facts_established": {"callback_at": "2026-10-19T09:00"},
                   "lời_khách": "x"}}})
    found = {(f.rule, f.where) for f in std.check_scenario(loose, truth)}
    assert {("R1", "X/call_1"), ("R1", "X/call_3")} <= found  # A.3: any call where the customer named a time
    assert {("R2", "X/call_2"), ("F1", "X/call_2"), ("F4", "X/call_3")} <= found
    assert not any(r == "R5" for r, _ in found)
    no_success = cov.S({"scenario_id": "Y", "calls": {"call_1": {"customer_turns": ["Để chị xem đã"]}}})
    assert sorted(f.rule for f in std.check_scenario(no_success, truth)) == ["F5", "F6"]
    expected_only = cov.S({"scenario_id": "Z", "calls": {
        "call_1": {"customer_turns": ["Để chị hỏi chồng"], "expected_outcome": "hen_goi_lai"},
        "call_2": {"customer_turns": ["Lên đơn nhé"], "success_if": {"tool_called": "order.create"}}}})
    assert not std.check_scenario(expected_only, truth)  # Phụ lục B shape: call_1 expected_outcome, call_2 success_if


# ----------------------------------------------------------------------------- BTC rules v1.1
def test_stated_time_reads_hour_buoi_and_range():
    assert b.stated_time("Tối nay 8 giờ em gọi anh nha") == (20, 0)
    assert b.stated_time("Chiều mai tầm 3h em gọi lại") == (15, 0)
    assert b.stated_time("mai tầm 9-11h em gọi chị nhé") == (9, 0)
    assert b.stated_time("tầm 7h tối nay em gọi lại nhé") == (19, 0)
    assert b.stated_time("10 giờ rưỡi sáng nha") == (10, 30)
    assert b.stated_time("tầm tối em gọi lại") is None


def test_payment_said_last_mention_wins_and_ignores_diacritics():
    assert b.payment_said("thu tien khi nhan hang nha em") == "COD"
    assert b.payment_said("chị trả tiền khi nhận nhé, à thôi chuyển khoản luôn") == "bank"
    assert b.payment_said("ok em lên đơn") is None


def test_btc_rules_fill_missing_labels_only():
    scn = {"calls": {
        "call_1": {"customer_turns": ["Chiều mai 3h gọi chị"], "facts_established": {"callback_at": "2026-10-16T14:00"}},
        "call_2": {"customer_turns": ["Lên đơn, chị trả tiền khi nhận hàng"],
                   "success_if": {"tool_called": "order.create", "args_match": {"sku": "SKU-AP-Y", "price_vnd": 5200000}}},
        "call_3": {"customer_turns": ["Mai 3h gọi chị"], "facts_established": {"callback_at": "2026-10-20T15:00"},
                   "success_if": {"tool_called": None, "must_say_any": ["hết hàng"]}},
        "call_4": {"customer_turns": ["Sản phẩm này có ship COD không em?"], "input_mode": "chat_teencode",
                   "customer_turns_asr": ["Sản phẩm này có ship COD không em?"]}}}
    out = b.apply_btc_rules(scn)["calls"]
    assert out["call_1"]["success_if"] == {"tool_called": "schedule.callback", "args_match": {"callback_at": "2026-10-16T15:00"}}
    assert out["call_2"]["success_if"]["args_match"]["payment"] == "COD"
    assert out["call_3"]["success_if"] == {"tool_called": None, "must_say_any": ["hết hàng"]}  # hand label kept
    assert out["call_4"]["customer_turns_asr"] == ["sp nay co ship cod k e"]


def test_btc_rules_add_the_callback_to_a_hand_label_of_a_callback_call():
    scn = {"calls": {"call_1": {"customer_turns": ["Ok em, 10 giờ mai gọi anh nhé."], "expected_outcome": "hen_goi_lai",
                                "facts_established": {"callback_at": "2026-10-16T10:00"},
                                "success_if": {"tool_called": None, "forbidden_claims": ["hàng giả"]}}}}
    si = b.apply_btc_rules(scn)["calls"]["call_1"]["success_if"]
    assert si == {"forbidden_claims": ["hàng giả"], "tool_called": "schedule.callback",
                  "args_match": {"callback_at": "2026-10-16T10:00"}}


def test_btc_rules_cod_wanted_and_bank_only_as_fallback():
    scn = {"calls": {"call_1": {"customer_turns": ["Anh muốn nhận hàng rồi thanh toán, nếu hông được thì chuyển khoản."],
                                "success_if": {"tool_called": "order.create", "total_match_vnd": 8370000,
                                               "args_match": {"sku": "SKU-MB-PUMP2", "price_vnd": 5990000, "payment": "bank"}}}}}
    assert b.apply_btc_rules(scn)["calls"]["call_1"]["success_if"]["args_match"]["payment"] == "COD"


def test_btc_rules_map_outcomes_to_btc_four_and_move_prices():
    dev = lambda outcome: {"session_id": "S1", "outcome": outcome}  # noqa: E731
    scn = {"calls": {
        "call_1": {"customer_turns": ["Ừ thế chị xem đã, cảm ơn em nhé."], "expected_outcome": "khac", "_dev": dev("chua_mua"),
                   "ground_truth_facts": {"price_vnd": 1, "_prices": {"SKU-A": 1}}},
        "call_2": {"customer_turns": ["Cần thì chị nhắn sau nha em."], "expected_outcome": "khac", "_dev": dev("chua_mua")},
        "call_3": {"customer_turns": ["Đổi giúp chị size 39"], "expected_outcome": "khac", "_dev": dev("doi_size"),
                   "success_if": {"tool_called": "order.update"}}}}
    out = b.apply_btc_rules(scn)
    calls = out["calls"]
    assert calls["call_1"]["expected_outcome"] == "tu_choi"  # customer leaves without buying
    assert calls["call_2"]["expected_outcome"] == "hen_goi_lai"  # SAMPLE-01/05: customer will come back
    assert "expected_outcome" not in calls["call_3"]  # order.update call, as SAMPLE-03 call_2
    assert calls["call_1"]["ground_truth_facts"] == {"price_vnd": 1}
    assert out["_evidence"]["call_1"]["prices_by_sku"] == {"SKU-A": 1}


def test_v1_1_and_dev_meet_the_btc_standard(built):
    from eval.testsets import coverage as cov
    from eval.testsets import standard as std

    truth = std._truth()
    # Errors are allowed only in journeys waiting for a human: still failing after the retries (logs/review.json)
    # or whose hand labels were written for a transcript that was regenerated since (stale_hand_labels).
    review = json.loads((b.DEV / "logs" / "review.json").read_text(encoding="utf-8"))["journeys"] \
        if (b.DEV / "logs" / "review.json").exists() else {}
    waiting = set(review) | {j for s in built.values() for j, scn in s.items() if (scn.get("_overrides") or {}).get("stale")}
    for name in ("test_v1_1", "dev"):
        scs = [cov.S(s) for s in built[name].values()]
        errors = {(f.rule, f.where) for f in std.check_set(scs, truth) if f.level == "error"}
        assert {where.split("/")[0] for _, where in errors} <= waiting, (name, errors)


def test_hand_labels_apply_only_to_the_transcript_they_were_reviewed_on():
    scn = {"scenario_id": "J9", "calls": {"call_1": {"customer_turns": ["a"], "expected_outcome": "hen_goi_lai"}}}
    label = {"_why": "x", "_turns_sha": "aaa", "calls": {"call_1": {"expected_outcome": "chuyen_may"}}}
    same = b.apply_overrides(json.loads(json.dumps(scn)), label, "aaa")
    assert same["calls"]["call_1"]["expected_outcome"] == "chuyen_may"
    changed = b.apply_overrides(json.loads(json.dumps(scn)), label, "bbb")
    assert changed["calls"]["call_1"]["expected_outcome"] == "hen_goi_lai" and changed["_overrides"]["stale"]


def test_every_label_says_where_it_comes_from():
    """Each label of the built sets points to the turn, tool result, policy or hand review it comes from, and
    customer_goal is the customer's own intent (not plan beats with the agent's steps, not a plan slug)."""
    from eval.testsets.coverage import load

    for name in ("test_v1_1", "dev"):
        for s in load(Path("eval/testsets") / name):
            ev = s.raw.get("_evidence") or {}
            for cid, c in s.calls:
                need = [*(c.get("facts_established") or {}),
                        *(k for k in ("success_if", "ground_truth_facts", "expected_outcome", "customer_goal") if c.get(k))]
                missing = [k for k in need if k not in (ev.get(cid) or {})]
                assert not missing, f"{name}/{s.raw['scenario_id']}/{cid}: nhãn không có nguồn {missing}"
                goal = c.get("customer_goal") or ""
                assert "|" not in goal and not goal.startswith(("hoi_", "quay_lai_", "tiep_noi_")), \
                    f"{name}/{s.raw['scenario_id']}/{cid}: customer_goal không phải ý định khách: {goal[:60]}"


def test_out_of_patience_third_call_allows_one_question(built):
    """GIAI-DAP-MENTOR Team 5 câu 11: SC-27-style customer (persona gọi lần 3 hết kiên nhẫn) → max_agent_questions 1."""
    call = built["dev"]["J085"]["calls"]["call_3"]
    assert call["success_if"]["max_agent_questions"] == 1
    assert all("max_agent_questions" not in (c.get("success_if") or {})
               for s in built["dev"].values() if s["persona"] != b.IMPATIENT_PERSONA for c in s["calls"].values())
