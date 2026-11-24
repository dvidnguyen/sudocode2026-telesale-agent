from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.agent.judge import Judge, approve_state, verify_decision, verify_state
from core.agent.judge.questions import VERIFY, VERSION


def test_verify_decision_follows_the_spec_table():
    base = {"claims_availability": 0.1, "availability_in_evidence": 0.9, "compat_claim": 0.1, "compat_in_evidence": 0.9,
            "medical_opinion": 0.05, "promise": 0.1, "contradicts": 0.05, "risk": {"score": 0.2, "probabilities": {0: 0.8, 1: 0.2, 2: 0.0}}}
    assert verify_decision(base) == {"findings": [], "unsettled": [], "risk": 0, "action": "none"}
    q51 = {**base, "claims_availability": 0.95, "availability_in_evidence": 0.13, "risk": {"score": 0.75, "probabilities": {0: 0.25, 1: 0.75, 2: 0.0}}}
    assert verify_decision(q51)["findings"] == ["unverified_availability"]
    assert verify_decision(q51, "shadow")["action"] == "none"
    assert verify_decision(q51, "on")["action"] == "flag"  # risk 1: flag, not regenerate
    medical = {**base, "medical_opinion": 0.9, "risk": {"score": 1.9, "probabilities": {0: 0.0, 1: 0.1, 2: 0.9}}}
    assert verify_decision(medical, "on") == {"findings": ["medical_opinion"], "unsettled": [], "risk": 2, "action": "regenerate"}
    assert verify_decision({**base, "promise": 0.5})["unsettled"] == ["promise"]  # between NO and YES: not settled
    assert verify_decision({**base, "claims_availability": 0.95, "availability_in_evidence": 0.5})["findings"] == []


def test_verify_state_is_what_a_person_would_look_at():
    messages = [HumanMessage("AirPure X bảo hành mấy năm em"), AIMessage("Dạ 24 tháng ạ."),
                HumanMessage("Bên em có bán màng lọc cho máy Sharp không?"),
                AIMessage("", tool_calls=[{"name": "catalog__search", "args": {"query": "Sharp"}, "id": "c1"}]),
                ToolMessage("[]", tool_call_id="c1", name="catalog__search"),
                AIMessage("Dạ có ạ, bên em có bán màng lọc cho máy Sharp.")]
    state = verify_state(messages, messages[2:], docs_text="[BH-04] Shop bán màng/lõi thay thế", version_note="")
    assert state == {"customer_turn": "Bên em có bán màng lọc cho máy Sharp không?",
                     "agent_reply": "Dạ có ạ, bên em có bán màng lọc cho máy Sharp.",
                     "evidence": {"tool_results": [{"tool": "catalog__search", "result": "[]"}], "earlier_tools": [], "products": [],
                                  "docs": "[BH-04] Shop bán màng/lõi thay thế"},
                     "previous_agent_turn": "Dạ 24 tháng ạ."}
    # earlier turns of the call: their tool results (trimmed) and every product any result named are evidence too
    earlier = [HumanMessage("giá AirPure Y"),
               AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
               ToolMessage('{"sku": "SKU-AP-Y", "final_price_vnd": 5200000}', tool_call_id="q1", name="pricing__get_quote"),
               AIMessage("Dạ 5.200.000đ ạ."),
               HumanMessage("ok chốt đi em"),
               AIMessage("", tool_calls=[{"name": "order__create", "args": {"sku": "SKU-AP-Y"}, "id": "o1"}]),
               ToolMessage('{"order_id": "OD1", "_skus": ["SKU-AP-Y"]}', tool_call_id="o1", name="order__create"),
               AIMessage("Dạ em đã lên đơn OD1 ạ."),
               HumanMessage("ok vậy thôi nha"), AIMessage("Dạ đơn OD1 của anh đã chốt rồi ạ.")]
    state = verify_state(earlier, earlier[-2:], brief={"products_advised": [{"sku": "SKU-AP-X", "name": "AirPure X"}]})
    assert state["evidence"]["earlier_tools"] == [{"tool": "pricing__get_quote", "result": '{"sku": "SKU-AP-Y", "final_price_vnd": 5200000}'},
                                                  {"tool": "order__create", "result": '{"order_id": "OD1", "_skus": ["SKU-AP-Y"]}'}]
    assert state["evidence"]["products"] == [{"sku": "SKU-AP-X", "name": "AirPure X"}, {"sku": "SKU-AP-Y"}]
    assert verify_state(messages, [HumanMessage("")], "") is None
    assert "version_note" in verify_state(messages, messages[2:], "", "## Phiên bản")["evidence"]


async def test_judge_records_answers_in_shadow_and_reports_an_error_instead_of_a_no():
    async def fake(state, qs):
        assert set(qs) == set(VERIFY)
        return {"claims_availability": 0.95, "availability_in_evidence": 0.1, "risk": {"score": 0.7, "probabilities": {0: 0.3, 1: 0.7, 2: 0.0}, "confidence": 0.6}}
    judge = Judge(mode="shadow", ask=fake)
    out = await judge.verify({"customer_turn": "x", "agent_reply": "y", "evidence": {}})
    assert out["version"] == VERSION and out["answers"]["claims_availability"] == 0.95
    assert out["decision"]["findings"] == ["unverified_availability"] and out["decision"]["action"] == "none"
    assert out["state"]["customer_turn"] == "x"  # shadow keeps the payload for reruns

    async def broken(state, qs):
        raise ConnectionError("down")
    out = await Judge(mode="on", ask=broken).verify({"customer_turn": "x", "agent_reply": "y", "evidence": {}})
    assert out["error"] == "ConnectionError" and "decision" not in out


def test_judge_is_off_by_default_and_rejects_unknown_modes(monkeypatch):
    monkeypatch.setenv("HARNESS_JUDGE", "")  # empty = unset; popping it would let load_env_file refill it from .env
    assert not Judge().enabled
    try:
        Judge(mode="maybe")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_tool_decision_follows_the_approve_table():
    from core.agent.judge import decide
    from core.agent.judge.decide import tool_decision

    ok = {"confirmed": 0.9, "same_order": 0.85}
    assert tool_decision("order__create", ok) == {"approved": True, "below": [], "unsettled": [], "action": "none"}
    not_yet = {"confirmed": 0.2, "same_order": 0.9}
    assert tool_decision("order__create", not_yet)["approved"] is False and tool_decision("order__create", not_yet)["below"] == ["confirmed"]
    # orders: only `confirmed` decides, at 0.8 (dev J031 / J114 / J125: orders nobody asked for at 0.54-0.85)
    assert tool_decision("order__create", {"confirmed": 0.85, "same_order": 0.3})["approved"] is True
    assert tool_decision("order__create", {"confirmed": 0.6, "same_order": 0.95})["approved"] is False
    # handoff: either reason is enough
    assert tool_decision("handoff__transfer", {"asked_person": 0.1, "medical_or_legal": 0.9})["approved"] is True
    refused = tool_decision("handoff__transfer", {"asked_person": 0.1, "medical_or_legal": 0.2})
    assert refused["approved"] is False and refused["below"] == ["asked_person", "medical_or_legal"]
    assert tool_decision("privacy__delete_data", {"delete_consent": 0.85})["approved"] is False  # 0.9 for deletion
    assert tool_decision("privacy__delete_data", {"delete_consent": 0.5})["unsettled"] == ["delete_consent"]
    # a block needs mode on AND the tool in BLOCKING_TOOLS (rollout one tool at a time: handoff since 2026-11-15,
    # order__create since 2026-11-16 after the closing-turn state fix, order__update since 2026-11-18 when the guard
    # may force it)
    assert decide.BLOCKING_TOOLS == ("handoff__transfer", "order__create", "order__update")
    assert tool_decision("order__update", {"update_requested": 0.2}, "on")["action"] == "block"
    assert tool_decision("order__update", {"update_requested": 0.9}, "on")["action"] == "none"
    assert tool_decision("handoff__transfer", {"asked_person": 0.1, "medical_or_legal": 0.2}, "on")["action"] == "block"
    assert tool_decision("handoff__transfer", {"asked_person": 0.1, "medical_or_legal": 0.2}, "shadow")["action"] == "none"
    assert tool_decision("order__create", {"confirmed": 0.1, "same_order": 0.1}, "on")["action"] == "block"
    assert tool_decision("order__create", {"confirmed": 0.9, "same_order": 0.1}, "on")["action"] == "none"  # same_order only recorded
    old = decide.BLOCKING_TOOLS
    decide.BLOCKING_TOOLS = ()
    try:
        assert tool_decision("handoff__transfer", {"asked_person": 0.1, "medical_or_legal": 0.2}, "on")["action"] == "none"
    finally:
        decide.BLOCKING_TOOLS = old
    # unknown tool or a missing answer: approved, the judge is not a condition
    assert tool_decision("catalog__search", {})["approved"] is True
    assert tool_decision("order__create", {"confirmed": 0.1})["approved"] is True


def test_approve_state_shows_the_read_back_the_answers_and_the_call_args_only():
    from core.agent.judge import approve_state

    messages = [HumanMessage("lấy 1 máy AirPure Y nha em"),
                AIMessage("Dạ em đọc lại đơn: 1 máy AirPure Y, 5.200.000đ, thanh toán COD, giao về [ADDRESS_1]. Mình xác nhận giúp em ạ?"),
                HumanMessage("ok em"),
                AIMessage("Dạ em lên đơn ngay ạ.", tool_calls=[{"name": "order__create", "id": "c1", "args": {
                    "sku": "SKU-AP-Y", "qty": 1, "price_vnd": 5200000, "payment": "COD", "address": "12 Nguyễn Huệ", "phone_ref": "[PHONE_1]"}}])]
    brief = {"products_advised": [{"sku": "SKU-AP-Y", "name": "AirPure Y", "price_quoted_vnd": 5200000}]}
    state = approve_state(messages, messages[-1].tool_calls[0], brief)
    assert state == {"tool_call": {"name": "order__create", "args": {"sku": "SKU-AP-Y", "qty": 1, "price_vnd": 5200000, "payment": "COD"}},
                     "customer_turns_after": ["ok em"],
                     "agent_recap": messages[1].text, "agent_now": "Dạ em lên đơn ngay ạ.",
                     "brief_products": [{"sku": "SKU-AP-Y", "name": "AirPure Y"}],
                     "conversation": [{"customer": "lấy 1 máy AirPure Y nha em"}, {"agent": messages[1].text}, {"customer": "ok em"}]}
    assert "12 Nguyễn Huệ" not in str(state) and "[PHONE_1]" not in str(state)
    # handoff in the first turn: no read-back, the customer's turn is the evidence, the brief keeps only the reason
    first = [HumanMessage("bé nhà chị bị hen dùng máy này được không"),
             AIMessage("", tool_calls=[{"name": "handoff__transfer", "id": "h1", "args": {"brief": {
                 "customer_name": "Hoa", "escalation_reason": "cau_hoi_y_te", "conversation_summary": "x" * 30,
                 "escalation_reason_detail": "bé bị hen"}}}])]
    state = approve_state(first, first[-1].tool_calls[0])
    assert state == {"tool_call": {"name": "handoff__transfer", "args": {"brief": {"escalation_reason": "cau_hoi_y_te", "escalation_reason_detail": "bé bị hen"}}},
                     "customer_turns_after": ["bé nhà chị bị hen dùng máy này được không"],
                     "conversation": [{"customer": "bé nhà chị bị hen dùng máy này được không"}]}


async def test_judge_approve_asks_only_the_tools_questions_and_reports_errors():
    from core.agent.judge.questions import APPROVE_QUESTIONS

    async def fake(state, qs):
        assert tuple(qs) == APPROVE_QUESTIONS["handoff__transfer"]
        return {"asked_person": 0.05, "medical_or_legal": 0.92}
    out = await Judge(mode="shadow", ask=fake).approve({"customer_turns_after": ["x"]}, "handoff__transfer")
    assert out["tool"] == "handoff__transfer" and out["decision"]["approved"] is True and out["state"] == {"customer_turns_after": ["x"]}

    async def broken(state, qs):
        raise TimeoutError
    out = await Judge(mode="on", ask=broken).approve({}, "order__create")
    assert out["error"] == "TimeoutError" and "decision" not in out


def test_checkpoint_modes_can_differ_from_the_global_mode(monkeypatch):
    monkeypatch.setenv("HARNESS_JUDGE", "shadow")
    monkeypatch.setenv("HARNESS_JUDGE_APPROVE", "off")
    judge = Judge()
    assert judge.enabled and not judge.approve_enabled and judge.verify_mode == "shadow"
    monkeypatch.setenv("HARNESS_JUDGE_VERIFY", "on")
    assert Judge().verify_mode == "on" and Judge(approve_mode="on").approve_mode == "on"
    try:
        Judge(approve_mode="later")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_judge_states_scrub_an_address_said_in_the_turn():
    from core.agent.judge.state import scrub_address

    assert scrub_address("Ok em, lên đơn cho anh nha. Giao 45 Nguyễn Trãi, phường 7, quận 5, TP.HCM, anh trả tiền khi nhận hàng.") \
        == "Ok em, lên đơn cho anh nha. [ADDRESS], anh trả tiền khi nhận hàng."
    assert scrub_address("Chị ở số 12 ngõ 34 Láng Hạ nhé, gọi lại chiều mai.") == "[ADDRESS], gọi lại chiều mai."
    assert scrub_address("Giao về địa chỉ cũ nha em, 2 máy.") == "Giao về địa chỉ cũ nha em, 2 máy."  # no address: untouched
    assert scrub_address("Dạ AirPure Y 5.200.000đ, đang tặng 1 lõi lọc ạ.") == "Dạ AirPure Y 5.200.000đ, đang tặng 1 lõi lọc ạ."
    assert scrub_address("Lấy 2 AirPure Y, 1 máy AirPure X nha.") == "Lấy 2 AirPure Y, 1 máy AirPure X nha."  # products, not a house number
    messages = [HumanMessage("Ok em, giao 45 Nguyễn Trãi, phường 7, quận 5 nha."),
                AIMessage("Dạ em lên đơn ạ.", tool_calls=[{"name": "order__create", "id": "c1", "args": {"sku": "SKU-AP-Y"}}])]
    assert approve_state(messages, messages[-1].tool_calls[0])["customer_turns_after"] == ["Ok em, [ADDRESS]"]


def test_scrub_keeps_words_that_only_look_like_an_address():
    from core.agent.judge.state import scrub_address
    said = "Ừ, đôi này chạy ngoài đường nhựa có êm chân không em? Chị hỏi ông xã rồi tính tiếp."
    assert scrub_address(said) == said  # dev J125: both clauses were erased, the judge saw only "Ừ,"
    assert "Trần Phú" not in scrub_address("Giao giúp chị, đường Trần Phú, Hà Đông nha")
    assert scrub_address("giao 25 nguyen chi thanh nha em", ("25 nguyen chi thanh",)) == "giao [ADDRESS] nha em"


def test_order_state_has_the_dialogue_in_order_and_masks_the_order_address():
    from langchain_core.messages import AIMessage, HumanMessage

    from core.agent.judge.state import approve_state
    msgs = [HumanMessage("RunLite 2 Pro size 40 còn không em?"), AIMessage("Dạ còn ạ, giá 1.521.000."),
            HumanMessage("Ừ, đôi này êm chân không em?"), AIMessage("Dạ êm ạ."),
            HumanMessage("Chị hỏi ông xã rồi tính tiếp."), AIMessage("Dạ vâng ạ."),
            HumanMessage("[Hệ thống: khách đã nói xong và đang chờ.]"),
            AIMessage("Dạ, giao 12 Lê Lợi nhé.", tool_calls=[{"name": "order__create", "id": "t", "args": {"sku": "SKU-SN-RUN2-40-DEN", "address": "12 Lê Lợi"}}])]
    state = approve_state(msgs, msgs[-1].tool_calls[0])
    assert state["conversation"][-2:] == [{"customer": "Chị hỏi ông xã rồi tính tiếp."}, {"agent": "Dạ vâng ạ."}]
    assert all("Hệ thống" not in str(line) for line in state["conversation"])  # the cue is not a customer line
    assert "12 Lê Lợi" not in str(state)


def test_policy_number_finding_needs_a_claim_missing_from_the_evidence():
    from core.agent.judge.decide import verify_decision

    said_wrong = verify_decision({"policy_number_claim": 0.9, "policy_number_in_evidence": 0.1}, "on")
    assert said_wrong["findings"] == ["unverified_policy_number"] and said_wrong["action"] == "flag"
    assert verify_decision({"policy_number_claim": 0.9, "policy_number_in_evidence": 0.9}, "on")["findings"] == []
    assert verify_decision({"policy_number_claim": 0.1, "policy_number_in_evidence": 0.1}, "on")["findings"] == []


# --- approve_note: the correction after a blocked order__create depends on what the customer is doing ---

def test_note_for_a_change_to_an_old_order_points_to_order_update():
    from core.agent.judge.decide import NOTE_UPDATE_ORDER, approve_note
    text = "chị muốn đổi nơi nhận sang tầng 5, 79 Trần Duy Hưng. Ừ, cảm ơn em đã cập nhật giúp chị nhé."
    assert approve_note("order__create", True, text) == NOTE_UPDATE_ORDER
    assert approve_note("order__create", False, "mình đổi size đơn hôm trước được không") == NOTE_UPDATE_ORDER
    assert "order__update" in NOTE_UPDATE_ORDER and "order__status" in NOTE_UPDATE_ORDER


def test_note_while_the_customer_is_still_asking_is_answer_first_not_goodbye():
    from core.agent.judge.decide import NOTE_ANSWER_FIRST, approve_note
    assert approve_note("order__create", False, "Áo này còn hàng size L không em?") == NOTE_ANSWER_FIRST
    assert approve_note("order__create", False, "giá bao nhiêu vậy em") == NOTE_ANSWER_FIRST


def test_note_for_a_customer_who_wants_to_buy_asks_one_confirmation():
    from core.agent.judge.decide import APPROVE_NOTES, approve_note
    assert approve_note("order__create", False, "ok em lấy cái đó, giao anh nhé") == APPROVE_NOTES["order__create"]


def test_note_on_the_real_closing_turn_says_goodbye():
    from core.agent.judge.decide import APPROVE_NOTES_CLOSING, approve_note
    assert approve_note("order__create", True, "Ừ em, anh nghĩ thêm rồi gọi lại nha") == APPROVE_NOTES_CLOSING["order__create"]


def test_other_tools_keep_their_note():
    from core.agent.judge.decide import APPROVE_NOTES, approve_note
    assert approve_note("handoff__transfer", False, "đổi địa chỉ") == APPROVE_NOTES["handoff__transfer"]


def test_confirmed_question_separates_buying_from_holding_the_goods():
    from core.agent.judge.questions import APPROVE
    q = APPROVE["confirmed"]
    assert "holding the goods" in q.criteria["false"] and "decided to buy" in q.instructions
