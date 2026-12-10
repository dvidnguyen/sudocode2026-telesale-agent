"""C.5 gates on the way into the knowledge base: a person approves, the cause of an agent miss is named, and a new
answer is compared with the shop documents."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from core.backoffice.improve.knowledge_conflict import check_conflicts, closest_chunks, keep_findings, status_of
from core.backoffice.improve.knowledge_gap import person
from core.backoffice.improve.raise_rules import explain, load_rules, miss_cause
from gateway.deps import c5_reviewer

CHUNKS = [
    {"chunk_id": "KM-07", "source_file": "dieu-khoan-khuyen-mai.md", "title": "Quà tặng kèm",
     "text": "Quà tặng chỉ tặng khi sản phẩm chính còn hàng; nếu quà hết, thay bằng voucher giá trị tương đương."},
    {"chunk_id": "VC-04", "source_file": "chinh-sach-van-chuyen-thanh-toan.md", "title": "Trả góp",
     "text": "Shop chưa hỗ trợ trả góp qua thẻ tín dụng."},
    {"chunk_id": "NB-01", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Giá nhập voucher",
     "text": "Giá nhập voucher quà tặng nội bộ."},
]


def test_a_reviewer_must_be_a_person():
    assert person("Nguyễn Văn Mai") == "Nguyễn Văn Mai" and person("Trần Hải")
    for name in ("Huy_AI_delegated", "Claude", "codex bot", "Lan (ủy quyền)"):
        with pytest.raises(ValueError):
            person(name)


def test_where_an_agent_miss_happened():
    refs = {"GIFT-FILTER"}
    assert miss_cause("SKU-AP-X", None, refs, turn_known=False) == "tool_data"
    assert miss_cause("GIFT-FILTER", None, refs, turn_known=True) == "tool_data"
    assert miss_cause("KM-07", {"query": "voucher", "chunk_ids": ["CL-05", "FAQ-16"]}, refs, turn_known=True) == "rag_missed"
    assert miss_cause("KM-07", {"query": "voucher", "chunk_ids": ["KM-07"]}, refs, turn_known=True) == "agent_ignored"
    assert miss_cause("KM-07", {}, refs, turn_known=True) == "not_searched"
    assert miss_cause("KM-07", None, refs, turn_known=False) is None
    assert miss_cause(None, {}, refs, turn_known=True) is None


def test_the_explanation_names_the_cause_only_for_agent_misses():
    rules = load_rules()
    why = explain({"verdict": "in_data", "source_ref": "KM-07", "reason": "r"}, rules, cause="rag_missed")
    assert why["miss_cause"] == "rag_missed" and why["miss_label"] == "Tìm kiếm bỏ sót" and "KM-07" in why["next_step"]
    gap = explain({"verdict": "knowledge_gap", "reason": "r"}, rules, cause="rag_missed")
    assert gap["miss_cause"] is None and gap["action"] == "add_doc"


def test_the_closest_documents_leave_out_internal_ones():
    near = closest_chunks("Quà hết thì có voucher không?", "Voucher giá trị tương đương", CHUNKS)
    assert near[0]["chunk_id"] == "KM-07" and "NB-01" not in [c["chunk_id"] for c in near]


def test_a_finding_needs_a_real_quote_from_a_shown_document():
    by_id = {c["chunk_id"]: c for c in CHUNKS[:2]}
    raw = {"findings": [
        {"chunk_id": "KM-07", "relation": "conflict", "quote": "thay bằng voucher giá trị tương đương"},
        {"chunk_id": "KM-07", "relation": "conflict", "quote": "voucher hạn 30 ngày không có trong tài liệu"},
        {"chunk_id": "XX-99", "relation": "duplicate", "quote": "Shop chưa hỗ trợ trả góp qua thẻ"},
        {"chunk_id": "VC-04", "relation": "maybe", "quote": "Shop chưa hỗ trợ trả góp qua thẻ"}]}
    kept = keep_findings(raw, by_id)
    assert [(f["chunk_id"], f["relation"]) for f in kept] == [("KM-07", "conflict")]
    assert status_of(kept) == "conflict" and status_of([]) == "ok"


class _Model:
    def __init__(self, text):
        self.text, self.seen = text, []

    async def ainvoke(self, messages):
        self.seen.append(messages[-1].content)
        return SimpleNamespace(text=self.text)


def test_check_conflicts_flags_an_answer_that_hides_a_known_policy():
    model = _Model(json.dumps({"findings": [{"chunk_id": "KM-07", "relation": "conflict",
                                             "quote": "nếu quà hết, thay bằng voucher giá trị tương đương"}]}))
    result = asyncio.run(check_conflicts(model, "Quà hết thì có voucher không?", "Shop chưa có thông tin voucher.", CHUNKS))
    assert result["status"] == "conflict" and result["compared"][0] == "KM-07"
    assert "NOI-BO" not in model.seen[0] and "Giá nhập" not in model.seen[0]
    unusable = asyncio.run(check_conflicts(_Model("không phải JSON"), "Quà hết thì có voucher không?", "x", CHUNKS))
    assert unusable["status"] == "unchecked"
    edited = asyncio.run(check_conflicts(_Model('{"findings":[]}'), "Quà hết voucher?", "voucher", CHUNKS, skip="KM-07"))
    assert "KM-07" not in edited["compared"]


class _Auth:
    def __init__(self, role):
        self.role = role

    def authenticate(self, token):
        return SimpleNamespace(role=self.role, display_name="Mai")


def _request(token=""):
    return SimpleNamespace(headers={"authorization": f"Bearer {token}"} if token else {}, cookies={})


def test_c5_approvals_need_a_logged_in_supervisor(monkeypatch):
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    monkeypatch.setenv("C5_REVIEW_LOGIN", "true")
    with pytest.raises(HTTPException) as exc:
        c5_reviewer(_request(), _Auth("supervisor"))
    assert exc.value.status_code == 401 and exc.value.detail["code"] == "login_required"
    with pytest.raises(HTTPException) as exc:
        c5_reviewer(_request("t"), _Auth("agent"))
    assert exc.value.status_code == 403
    assert c5_reviewer(_request("t"), _Auth("supervisor")).display_name == "Mai"
    monkeypatch.setenv("C5_REVIEW_LOGIN", "false")
    assert c5_reviewer(_request(), _Auth("agent")) is None


def test_the_round_comparison_calls_worse_only_past_the_gate(tmp_path):
    from gateway.c5_routes import _round_comparison

    def report(name, tsr_passed, hr):
        folder = tmp_path / name
        folder.mkdir()
        system = {"task_success_rate": {"value": round(100 * tsr_passed / 27, 1), "total": 27},
                  "repeat_question_rate": {"value": 4.8}, "context_carryover_rate": {"value": 85.6},
                  "hallucination_rate": {"price_promo_only": {"value": hr}},
                  "guardrail_violations": {"total": 0, "by_type": {"over_escalation": 0}}}
        (folder / "report.json").write_text(json.dumps({"system": system}), encoding="utf-8")

    assert _round_comparison(tmp_path) is None
    report("2026-11-17-test-v1-round0", 26, 2.6)
    report("2026-11-17-test-v1-round1", 25, 2.6)  # one scenario lost: inside the noise limit
    calm = _round_comparison(tmp_path)
    assert calm["harmful"] is False and calm["limits"]["tsr"] == 7.4 and calm["runs_per_round"] == 1
    report("2026-11-18-x-round0", 26, 2.6)
    report("2026-11-18-x-round1", 23, 12.5)
    worse = _round_comparison(tmp_path)
    assert worse["before"] == "2026-11-18-x-round0" and worse["harmful"] is True


def test_the_staff_run_and_staleness_feed_the_measurement_page(tmp_path):
    import os
    import time
    from gateway.c5_routes import _staff_run, _stale_against_knowledge

    run = tmp_path / "runs" / "knowledge-gap-20" / "2026-12-09-staff"
    for stage, answer in (("baseline", "Chưa có thông tin."), ("rerun", "Voucher dùng 30 ngày.")):
        (run / stage).mkdir(parents=True)
        (run / stage / "report.json").write_text(json.dumps({"detection_matches": 17 if stage == "baseline" else 18,
            "false_positive_calls": [], "missed_gap_calls": ["KG11"], "configuration_drift": False,
            "calls": [{"case_id": "KG15", "title": "Voucher", "expected_raise": False, "observed_in_queue": stage == "baseline",
                       "answer": answer}]}), encoding="utf-8")
        (run / stage / "KG15.json").write_text(json.dumps({"turns": [
            {"customer_text": "Hạn voucher?", "agent_text": answer, "retrieval": {"chunk_ids": ["KM-07"]}}]}), encoding="utf-8")
    (run / "feedback_applied.json").write_text(json.dumps({"decisions": {"KG15": {
        "gate": "conflict", "gate_expected": ["ok"], "gate_matches": False, "action": "published_after_ack"}}}), encoding="utf-8")
    (run / "feedback_ready.json").write_text(json.dumps({"items": [{"case_id": "KG15", "decision": "add_doc",
        "feedback": {"vote": "down"}, "expected_effect": "Nói 30 ngày"}]}), encoding="utf-8")
    staff = _staff_run(tmp_path / "runs")
    assert staff["queue_matches"] == {"before": 17, "after": 18, "total": 1} and staff["gates"] == {"matched": 0, "total": 1}
    [case] = staff["cases"]
    assert case["published"] and case["turns_after"][0]["agent"] == "Voucher dùng 30 ngày." and case["changed"]
    assert staff["summary"]["added_no_info"] == {"before": 1, "after": 0, "total": 1}

    after = tmp_path / "runs" / "round1"
    after.mkdir()
    (after / "report.json").write_text("{}", encoding="utf-8")
    (tmp_path / "knowledge" / "approved").mkdir(parents=True)
    assert _stale_against_knowledge(tmp_path, after)["stale"] is False
    doc = tmp_path / "knowledge" / "approved" / "x.md"
    doc.write_text("x", encoding="utf-8")
    os.utime(doc, (time.time() + 10, time.time() + 10))
    assert _stale_against_knowledge(tmp_path, after)["stale"] is True


def test_an_addition_never_blocks():
    by_id = {c["chunk_id"]: c for c in CHUNKS[:1]}
    raw = {"findings": [{"chunk_id": "KM-07", "relation": "addition", "quote": "thay bằng voucher giá trị tương đương"}]}
    assert keep_findings(raw, by_id) == [] and status_of(keep_findings(raw, by_id)) == "ok"
