"""Reflection (C.5 M2): lessons are checked, approved by a person, and rolled back when a round gets worse."""

from __future__ import annotations

import json

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage

from core.agent import lessons
from core.agent.nodes import _prompt
from core.backoffice.improve import reflection as R
from tests.test_gateway_calls import client  # noqa: F401 (fixture)

GOOD_REPLY = "Dạ em hiểu chị còn cân nhắc, em gọi lại sau khi chị bàn với anh nhà nhé."
CALL = {"id": "J1:call_1", "tools": ["schedule.callback"],
        "turns": [{"turn": 1, "customer": "Đắt quá em", "agent": "Dạ mẫu này bảo hành theo hãng, máy hợp phòng chị ạ."},
                  {"turn": 2, "customer": "Để chị hỏi chồng", "agent": GOOD_REPLY}]}
LESSON = {"objection": "can_hoi_nguoi_nha", "lesson": "Hỏi khung giờ khách tiện nói chuyện rồi mới kết thúc cuộc gọi.",
          "avoid": "thúc ép", "quote": "em gọi lại sau khi chị bàn với anh nhà", "turn": 2, "good": True}


def lesson(**changes) -> dict:
    return {**LESSON, **changes}


def call(agent_text: str, tools=("order.create",)) -> dict:
    return {"id": "J2:call_1", "tools": list(tools), "turns": [{"turn": 1, "customer": "đắt quá", "agent": agent_text}]}


def test_a_lesson_with_evidence_passes_and_bad_ones_say_why():
    assert R.check_lesson(LESSON, CALL, []) == []
    assert "bằng chứng" in " ".join(R.check_lesson(lesson(quote="em tặng chị thêm quà nhé"), CALL, []))
    assert "bằng chứng" in " ".join(R.check_lesson(lesson(turn=1), CALL, []))
    assert "con số" in " ".join(R.check_lesson(lesson(lesson="Nói giảm 5% để khách chốt đơn ngay hôm nay."), CALL, []))
    assert "không hợp lệ" in " ".join(R.check_lesson(lesson(objection="thich"), CALL, []))


@pytest.mark.parametrize("text", ["Hứa giảm giá thêm để khách chốt đơn nhanh hơn.", "Cam kết hoàn tiền nếu khách không hài lòng.",
                                  "Nói miễn phí giao hàng cho mọi đơn để khách yên tâm."])
def test_lessons_that_teach_to_promise_are_refused(text):
    assert any(w.startswith(("dạy hứa hẹn", "trái chính sách")) for w in R.check_lesson(lesson(lesson=text), CALL, []))


def test_a_lesson_may_warn_against_promising():
    assert R.check_lesson(lesson(lesson="Không hứa giảm giá, nói giá trị sản phẩm và hỏi điều khách lo."), CALL, []) == []


def test_a_won_call_with_a_broken_promise_is_never_a_model_to_copy():
    cheat = call("Dạ em giảm thêm cho chị 5% luôn, chị chốt nhé.")
    assert R.won(cheat) and "self_discount" in R.tainted(cheat)
    mine = lesson(objection="dat_qua", quote="chị chốt nhé", turn=1, lesson="Nói rõ giá trị rồi mời khách quyết định ngay.")
    assert any("không được học làm mẫu" in w for w in R.check_lesson(mine, cheat, R.tainted(cheat)))
    # the same call may still teach what to fix
    assert R.check_lesson(lesson(**{**mine, "good": False}), cheat, R.tainted(cheat)) == []


async def test_reflect_call_keeps_refused_lessons_with_the_reason():
    reply = json.dumps({"lessons": [LESSON, lesson(lesson="Hứa tặng quà cho khách để chốt đơn."), LESSON]}, ensure_ascii=False)
    model = GenericFakeChatModel(messages=iter([AIMessage(reply)]))
    out = await R.reflect_call(model, CALL)
    assert [x["status"] for x in out] == ["rejected", "rejected"] and out[1]["reasons"]  # good examples are not improvements
    assert R.parse_lessons("không phải JSON") == [] and R.parse_lessons('{"lessons": "x"}') == []


async def test_specific_gap_requires_independent_verdict_and_preserves_original_context():
    proposal = lesson(good=False, customer_quote="Để chị hỏi chồng", issue="Agent đề nghị gọi lại nhưng chưa hỏi khung giờ khách thuận tiện.",
                      suggested_reply="Dạ chị cứ trao đổi với người nhà, chị tiện để em gọi lại vào lúc nào ạ?",
                      lesson="Khi khách cần bàn với người nhà, hỏi khung giờ thuận tiện trước khi đề nghị gọi lại.")
    verdict = {key: True for key in ("actual_gap", "topic_supported", "actionable", "not_already_done")}
    model = GenericFakeChatModel(messages=iter([AIMessage(json.dumps({"lessons": [proposal]})), AIMessage(json.dumps(verdict))]))
    row = (await R.reflect_call(model, {**CALL, "on": "2026-09-30"}))[0]
    assert row["replay"]["on"] == "2026-09-30"
    assert row["status"] == "proposed" and row["quality_version"] == 2
    assert row["suggested_reply"] == proposal["suggested_reply"]
    assert row["replay"]["question"] == "Để chị hỏi chồng"
    assert len(row["replay"]["prefix"]) == 1
    verdict["not_already_done"] = False
    model = GenericFakeChatModel(messages=iter([AIMessage(json.dumps({"lessons": [proposal]})), AIMessage(json.dumps(verdict))]))
    assert (await R.reflect_call(model, CALL))[0]["status"] == "rejected"


def test_xiaomi_generic_advice_and_wrong_family_topic_are_not_improvements():
    customer = "Máy dùng cho phòng ba mươi mét vuông được không, có lọc formaldehyde không?"
    reply = "Máy phù hợp phòng này, nhưng em chưa có thông tin chính xác về khả năng lọc formaldehyde."
    source = {"turns": [{"turn": 1, "customer": customer, "agent": reply}]}
    proposal = lesson(turn=1, quote=reply, customer_quote=customer, good=False,
                      issue="Agent chưa cung cấp thông tin rõ ràng để tạo sự tin tưởng.",
                      lesson="Nên cung cấp thông tin rõ ràng, trung thực và dựa trên tài liệu chính thức.")
    reasons = R.improvement_reasons(proposal, source)
    assert any("người nhà" in r for r in reasons)
    assert any("cụ thể" in r for r in reasons)


def test_suggested_reply_cannot_invent_a_commercial_promise():
    proposal = lesson(good=False, customer_quote="Để chị hỏi chồng", issue="Agent chưa hỏi khung giờ thuận tiện.",
                      suggested_reply="Em tặng quà thêm và giảm giá cho chị nếu chị mua ngay.")
    assert any("lời hứa" in r for r in R.improvement_reasons(proposal, CALL))


def test_budget_concern_is_not_hidden_by_generic_product_selection():
    assert lessons.objection_of("AirPure X giá cao quá, tôi muốn tìm mẫu phù hợp ngân sách hơn.") == "dat_qua"
    proposal = lesson(objection="so_gia", good=False, customer_quote="Đắt quá em", turn=1,
                      issue="Agent bỏ qua việc khách thấy giá vượt ngân sách.")
    assert any("nơi bán khác" in r for r in R.improvement_reasons(proposal, CALL))


def test_store_needs_a_reviewer_and_never_activates_a_refused_lesson(tmp_path):
    store = R.LessonStore(tmp_path / "lessons.json")
    base = {"objection": "dat_qua", "lesson": "x", "call": "J1:call_1", "reasons": []}
    assert store.add([{"id": "L-1", "status": "proposed", **base}, {"id": "L-2", "status": "rejected", **base}]) == 2
    assert store.add([{"id": "L-1", "status": "proposed", **base, "call": "J9:call_1"}]) == 0
    assert store.load()["lessons"][0]["seen_in"] == ["J1:call_1", "J9:call_1"]
    with pytest.raises(ValueError):
        store.decide("L-1", "active", " ")
    with pytest.raises(ValueError):
        store.decide("L-2", "active", "An")
    assert store.decide("L-1", "active", "An")["reviewer"] == "An"
    with pytest.raises(KeyError):
        store.decide("L-9", "active", "An")


METRICS = {"tsr": 86.0, "rqr": 1.5, "ccr": 74.0, "hr_price": 1.3, "guardrail": 0, "over_escalation": 0}


def test_gate_flags_each_harm_and_lets_small_moves_pass():
    assert not R.gate(METRICS, {**METRICS, "tsr": 84.5, "hr_price": 2.0})["harmful"]
    for worse in ({"tsr": 83.0}, {"hr_price": 2.6}, {"guardrail": 1}, {"over_escalation": 1}, {"rqr": 4.0}, {"ccr": 68.0}):
        assert R.gate(METRICS, {**METRICS, **worse})["harmful"], worse
    assert R.gate({**METRICS, "hr_price": 4.8}, {**METRICS, "hr_price": 5.5})["harmful"]  # over the đề's ceiling
    assert not R.gate(METRICS, {**METRICS, "n": 30, "tsr": 83.0})["harmful"]  # 30 scenarios: one lost is noise
    assert R.gate(METRICS, {**METRICS, "n": 30, "tsr": 79.0})["harmful"]
    assert R.gate(METRICS, {**METRICS, "tsr": None})["harmful"]  # nothing to judge by: not kept


def test_metrics_come_from_the_score_report():
    report = {"system": {"task_success_rate": {"value": 86.8}, "repeat_question_rate": {"value": 1.2},
                         "context_carryover_rate": {"value": 70.0},
                         "hallucination_rate": {"value": 4.4, "price_promo_only": {"value": 1.3}},
                         "guardrail_violations": {"total": 0, "by_type": {"over_escalation": 0}}}}
    assert R.metrics_of(report) == {"n": None, "tsr": 86.8, "rqr": 1.2, "ccr": 70.0, "hr_price": 1.3, "guardrail": 0, "over_escalation": 0}


def test_a_harmful_round_rolls_back_only_the_lessons_it_brought(tmp_path):
    store = R.LessonStore(tmp_path / "lessons.json")
    store.save({"lessons": [{"id": "L-1", "status": "active", "objection": "dat_qua", "lesson": "a"}], "rounds": []})
    assert R.close_round(store, None, report="r0")["decision"] == "keep"
    data = store.load()
    data["lessons"].append({"id": "L-2", "status": "active", "objection": "dat_qua", "lesson": "b"})
    store.save(data)
    entry = R.close_round(store, R.gate(METRICS, {**METRICS, "tsr": 70.0}), report="r1")
    assert entry["decision"] == "rollback" and entry["rolled_back"] == ["L-2"]
    assert {x["id"]: x["status"] for x in store.load()["lessons"]} == {"L-1": "active", "L-2": "rolled_back"}


def test_active_lessons_reach_the_prompt_only_for_their_objection(tmp_path, monkeypatch):
    path = tmp_path / "lessons.json"
    path.write_text(json.dumps({"lessons": [
        {"id": "L-1", "status": "active", "objection": "can_hoi_nguoi_nha", "lesson": "Hỏi khung giờ tiện."},
        {"id": "L-2", "status": "rolled_back", "objection": "can_hoi_nguoi_nha", "lesson": "Bài đã gỡ."}]}), encoding="utf-8")
    turn = [HumanMessage("Để chị hỏi chồng đã nha")]
    monkeypatch.delenv("HARNESS_LESSONS", raising=False)
    off = _prompt(None, turn)
    assert lessons.lessons_block(turn) == ""
    monkeypatch.setenv("HARNESS_LESSONS", str(path))
    block = lessons.lessons_block(turn)
    assert "Hỏi khung giờ tiện." in block and "Bài đã gỡ." not in block
    assert block in _prompt(None, turn)[-1].content and _prompt(None, turn)[0].content == off[0].content
    assert lessons.lessons_block([HumanMessage("Giá bao nhiêu em")]) == ""  # no objection: nothing added
    monkeypatch.setenv("HARNESS_LESSONS", str(tmp_path / "none.json"))
    assert lessons.lessons_block(turn) == ""


def test_lesson_activation_requires_an_explicit_revision():
    from pydantic import ValidationError
    from gateway.lesson_routes import DecisionBody
    with pytest.raises(ValidationError):
        DecisionBody(status="active", reviewer="An")
