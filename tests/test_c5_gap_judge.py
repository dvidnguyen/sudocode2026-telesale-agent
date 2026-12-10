"""C.5 gap judge (`core/backoffice/improve/gap_judge.py`) with a fake model: no API call."""
import asyncio
import json

import pytest
from langchain_core.messages import AIMessage

from core.backoffice.improve.gap_judge import judge_gaps, review_call, shop_knowledge, transcript
from core.backoffice.improve.raise_rules import explain, load_rules, recorded_topic

KNOWLEDGE = ("[VC-02] Các ngành khác: **25.000đ** nội thành.\nSKU-SN-TRK,Giày trekking HikePro\n"
             "[FAQ-03] Tài liệu không có thông tin về formaldehyde.", {"VC-02", "FAQ-03", "SKU-SN-TRK", "SKU-SN-RUN1"})
SHIP = {"data_source": "VC-02", "data_quote": "Các ngành khác: 25.000đ nội thành"}
TURNS = [{"turn": 1, "customer_text": "số em 0901234567, phí giao sao", "agent_text": "Dạ để em xem",
          "tool_calls": [{"name": "catalog.search", "status": "empty", "summary": "0 kết quả"}],
          "guard": [{"action": "fallback"}], "fallback": "guard"}]


class Model:
    def __init__(self, content):
        self.content, self.seen = content, []

    async def ainvoke(self, messages):
        self.seen.append(messages)
        return AIMessage(self.content)


def answer(cid="a", **over):
    return {"id": cid, "understandable": True, "about_shop": True, "needs_customer_detail": False, "needs_person": False, "answered_in_call": False,
            "data_source": None, "reason": "lý do", **over}


def judge(*answers, content=None, ids=("a",)):
    model = Model(content or json.dumps({"results": list(answers)}))
    got = asyncio.run(judge_gaps(model, TURNS, [{"id": i, "question": "câu hỏi"} for i in ids], KNOWLEDGE))
    return got, model


@pytest.mark.parametrize("over, verdict", [
    ({}, "knowledge_gap"),
    ({"understandable": False, "about_shop": False}, "unclear"),
    ({"about_shop": False, "answered_in_call": True}, "off_topic"),
    ({"needs_person": True, **SHIP}, "needs_human"),
    ({"answered_in_call": True, **SHIP}, "answered"),
    # What the agent said never takes out a question the data cannot answer.
    ({"answered_in_call": True}, "knowledge_gap"),
    ({"answered_in_call": True, **SHIP, "missing": "shop có bán máy giặt không"}, "knowledge_gap"),
    (SHIP, "in_data"),
    ({"needs_customer_detail": True}, "unclear"),
    ({"needs_customer_detail": True, "answered_in_call": True}, "unclear"),
    ({"needs_customer_detail": True, "needs_person": True}, "needs_human"),
    ({"data_source": "xem SKU-SN-TRK trong catalog", "data_quote": "Giày trekking HikePro"}, "in_data"),
    # Claims that do not hold up keep the case in the queue.
    ({**SHIP, "missing": "kích thước lúc gấp"}, "knowledge_gap"),
    ({**SHIP, "data_source": "VC-99"}, "knowledge_gap"),
    ({**SHIP, "data_source": "SKU-SN-RUN10"}, "knowledge_gap"),
    ({**SHIP, "data_source": "catalog"}, "knowledge_gap"),
    ({"data_source": "VC-02"}, "knowledge_gap"),
    ({**SHIP, "data_quote": "bình chịu được nước sôi 100 độ"}, "knowledge_gap"),
    ({**SHIP, "data_quote": "25.000đ"}, "knowledge_gap"),
    ({"data_source": "FAQ-03", "data_quote": "không có thông tin về formaldehyde"}, "knowledge_gap"),
])
def test_verdict_comes_from_the_answers(over, verdict):
    got, _ = judge(answer(**over))
    assert got["a"]["verdict"] == verdict


@pytest.mark.parametrize("bad", [
    answer(understandable="no"), {k: v for k, v in answer().items() if k != "about_shop"}, answer("other"), "text",
])
def test_a_malformed_or_unknown_item_stays_unjudged(bad):
    got, _ = judge(bad)
    assert got == {}


def test_one_call_judges_every_question_and_fenced_json_is_read():
    body = "```json\n" + json.dumps({"results": [answer("a"), answer("b", understandable=False)]}) + "\n```"
    got, model = judge(content=body, ids=("a", "b"))
    assert [got[i]["verdict"] for i in ("a", "b")] == ["knowledge_gap", "unclear"] and len(model.seen) == 1


def scan(new, questions=()):
    body = json.dumps({"results": [], "new_questions": new})
    return asyncio.run(review_call(Model(body), TURNS, list(questions), KNOWLEDGE))[1]


def found(**over):
    defaults = {"missing": None if over.get("data_source") else "công dụng nấu cơm", "customer_quote": "phí giao sao"}
    item = answer(**({"question":"Nồi chiên có nấu cơm được không?", "turn":1} | defaults | over))
    del item["id"]
    return item


def test_the_scan_keeps_a_confidently_answered_question_that_nothing_recorded():
    [got] = scan([found(agent_claimed_without_data=True, rule="R-ATTR")])
    assert (got["turn"], got["tags"], got["rule"]) == (1, ["unsupported_claim"], "R-ATTR")
    assert got["rules_version"] == load_rules()["version"]


@pytest.mark.parametrize("item", [
    found(data_source="VC-02", data_quote="Các ngành khác: 25.000đ nội thành"),  # the data answers it
    found(about_shop=False),
    {**found(), "turn": 9},  # no such customer turn
    {**found(), "question": "  "},
    {k: v for k, v in found().items() if k != "understandable"},
    "text",
])
def test_the_scan_drops_what_is_not_a_well_formed_gap(item):
    assert scan([item]) == []


def test_scan_does_not_invent_airpure_gift_question_from_agent_reply():
    item = found(question="Mua AirPure X có tặng màng lọc không?", missing=None,
                 customer_quote="ok báo giá mẫu này đi em", reason="GIFT-FILTER đã có và agent đã trả lời đúng.")
    turns = [{"turn": 1, "customer_text": "ok báo giá mẫu này đi em", "agent_text": "Có tặng màng lọc."}]
    model = Model(json.dumps({"results": [], "new_questions": [item]}))
    assert asyncio.run(review_call(model, turns, [], KNOWLEDGE))[1] == []
    assert scan([found(customer_quote="câu khách không hề nói")]) == []


def test_promotion_code_is_a_valid_citable_source():
    knowledge = shop_knowledge()
    assert "GIFT-FILTER" in knowledge[1]
    quote = '"name": "Tặng 1 màng lọc khi mua AirPure X/Y"'
    model = Model(json.dumps({"results": [answer(data_source="GIFT-FILTER", data_quote=quote, answered_in_call=True)]}))
    result = asyncio.run(judge_gaps(model, TURNS, [{"id":"a","question":"Mua AirPure X có quà gì?"}], knowledge))
    assert result['a']['verdict'] == 'answered'
    assert result['a']['source_ref'] == 'GIFT-FILTER'


def test_the_scan_does_not_add_a_question_twice():
    assert scan([found()], [{"id": "a", "question": "Nồi chiên có nấu cơm được không?"}]) == []
    assert len(scan([found(), found()])) == 1


def test_a_call_with_no_recorded_question_is_still_read():
    model = Model(json.dumps({"results": [], "new_questions": [found(health=True)]}))
    verdicts, new = asyncio.run(review_call(model, TURNS, [], KNOWLEDGE))
    assert verdicts == {} and new[0]["tags"] == ["health"] and len(model.seen) == 1


def test_the_prompt_carries_the_rules_file_as_the_screen_shows_it():
    _, model = judge(answer())
    system, rules = model.seen[0][0].content, load_rules()
    assert all(c["id"] in system and c["guidance"] in system for c in rules["cases"])
    changed = {**rules, "version": 7, "cases": [{**rules["cases"][0], "guidance": "Luật mới của nhóm."}]}
    probe = Model(json.dumps({"results": []}))
    asyncio.run(review_call(probe, TURNS, [{"id": "a", "question": "q"}], KNOWLEDGE, changed))
    assert "Luật mới của nhóm." in probe.seen[0][0].content and "version 7" in probe.seen[0][0].content


def test_one_judgement_decides_both_the_raise_rule_and_its_topic():
    got, model = judge(
        answer("a", rule="R-POLICY", topic="price"),
        answer("b", about_shop=False, topic="product"),
        answer("c", health=True, rule="R-HEALTH", topic="policy"),
        answer("d", rule="R-POLICY", topic="unknown-id"),
        ids=("a", "b", "c", "d"),
    )
    assert len(model.seen) == 1
    assert (got["a"]["verdict"], got["a"]["rule"], got["a"]["topic"]) == ("knowledge_gap", "R-POLICY", "price")
    assert got["b"]["topic"] is None
    assert got["c"]["topic"] == "health"
    assert got["d"]["topic"] is None
    rules = load_rules()
    assert all(topic["guidance"] in model.seen[0][0].content for topic in rules["topics"])
    assert recorded_topic(got["d"], rules) is None
    assert recorded_topic({**got["d"], "rules_version": rules["topics_since_version"] - 1}, rules) == "policy"


def test_topic_conditions_are_used_in_the_actual_judge_prompt():
    _, model = judge(answer())
    prompt = model.seen[0][0].content
    for topic in load_rules()['topics']:
        assert topic['raise_guidance'] in prompt
        assert topic['skip_guidance'] in prompt


def test_health_handoff_does_not_hide_an_unanswered_product_safety_fact():
    got, _ = judge(answer(health=True, rule='R-HEALTH', needs_person=True,
                           missing='an toàn phễu cho người dị ứng latex', topic='health'))
    assert got['a']['verdict'] == 'knowledge_gap'
    assert got['a']['topic'] == 'health'
    # A personal record or pure transfer request still needs a person.
    got, _ = judge(answer(health=True, rule='S-PERSON', needs_person=True))
    assert got['a']['verdict'] == 'needs_human'


def test_the_verdict_keeps_what_is_missing_and_what_was_read():
    got, _ = judge(answer(missing="dịch vụ gói quà"))
    assert got["a"]["missing"] == "dịch vụ gói quà"
    assert "1 sản phẩm" not in got["a"]["checked"] and "catalog 2 sản phẩm" in got["a"]["checked"]
    assert judge(answer(missing="null"))[0]["a"]["missing"] is None


@pytest.mark.parametrize("verdict, rule, tags, kind, action", [
    ("knowledge_gap", "R-POLICY", [], "Chính sách, dịch vụ", "add_doc"),
    ("knowledge_gap", "R-ITEM", [], "Mặt hàng", "add_doc"),
    ("knowledge_gap", "R-ATTR", ["unsupported_claim"], "Thông số, công dụng", "add_doc"),
    ("knowledge_gap", "R-ATTR", ["health"], "Y tế, an toàn", "specialist"),
    ("knowledge_gap", None, [], "Chưa phân loại", "add_doc"),
    ("knowledge_gap", "S-CHAT", [], "Chưa phân loại", "add_doc"),
    ("in_data", "S-IN-DATA", [], None, "fix_agent"),
    ("live_data", "S-LIVE", [], None, "system_data"),
    ("known_unknown", "S-KNOWN", [], None, "known"),
    ("internal", "S-INTERNAL", [], None, "none"),
])
def test_labels_come_from_the_verdict_not_from_the_model(verdict, rule, tags, kind, action):
    got = explain({"verdict": verdict, "rule": rule, "tags": tags}, load_rules())
    assert (got["kind"], got["action"]) == (kind, action) and got["next_step"]


def test_every_raise_rule_names_its_kind():
    assert all(c.get("kind") for c in load_rules()["cases"] if c["action"] == "raise")


def test_broken_reply_raises_so_the_caller_keeps_the_cases():
    with pytest.raises(ValueError):
        judge(content="không phải JSON")


def test_the_model_gets_the_whole_call_masked_with_what_the_system_did():
    _, model = judge(answer())
    sent = model.seen[0][1].content
    assert "0901234567" not in sent and "catalog.search empty" in sent and "replaced the agent's answer" in sent
    assert "Turn 1 customer" in transcript(TURNS)


def test_shop_knowledge_holds_no_staff_only_numbers():
    text, ids = shop_knowledge()
    assert "VC-02" in ids and "SKU-SN-TRK" in ids
    assert not any(i.startswith(("NB-", "NQ-", "CL-")) for i in ids)
    # The replaced return policy is there for old orders, and says so.
    old = next(i for i in ids if i.startswith("DT-OLD"))
    assert "HẾT HIỆU LỰC: chỉ áp dụng" in text.split(f"[{old}]", 1)[1].split("\n", 1)[0]
    assert "CONFIDENTIAL" not in text and "Giá nhập tham khảo" not in text


def test_catalog_lines_can_be_quoted_back_as_they_are():
    text, ids = shop_knowledge()
    line = next(x for x in text.splitlines() if x.startswith("SKU-SN-TRK:"))
    assert "Giày trekking HikePro" in line and '""' not in line and "SKU-SN-TRK" in ids
    got = asyncio.run(judge_gaps(Model(json.dumps({"results": [answer(data_source="SKU-SN-TRK", data_quote=line)]})),
                                 TURNS, [{"id": "a", "question": "có giày leo núi không"}], (text, ids)))
    assert got["a"]["verdict"] == "in_data"


NOTE = ("[TEAMGAP-1] Câu hỏi đã duyệt\nShop chưa công bố mức nhiệt chịu nước sôi của bình này.\n\n"
        "[FAQ-03] Tài liệu không có thông tin về formaldehyde.\n\n[VC-02] Phí giao 25.000đ nội thành.")


def judged(**over):
    model = Model(json.dumps({"results": [answer(missing="mức nhiệt", **over)]}))
    got = asyncio.run(judge_gaps(model, TURNS, [{"id": "a", "question": "q"}],
                                 (NOTE, {"TEAMGAP-1", "FAQ-03", "VC-02"})))
    return got["a"]["verdict"]


def test_a_gap_the_team_already_recorded_as_unknown_is_not_raised_again():
    quote = "Shop chưa công bố mức nhiệt chịu nước sôi"
    assert judged(known_unknown_source="TEAMGAP-1", known_unknown_quote=quote) == "known_unknown"


@pytest.mark.parametrize("source, quote", [
    ("FAQ-03", "không có thông tin về formaldehyde"),  # an original shop document: still a gap
    ("TEAMGAP-9", "Shop chưa công bố mức nhiệt chịu nước sôi"),  # no such document
    ("TEAMGAP-1", "không có thông tin về formaldehyde"),  # the sentence is in another document
    ("TEAMGAP-1", "mức nhiệt chịu nước sôi của bình này"),  # does not say there is no information
    ("TEAMGAP-1", ""),
])
def test_the_recorded_unknown_claim_is_checked(source, quote):
    assert judged(known_unknown_source=source, known_unknown_quote=quote) == "knowledge_gap"


@pytest.mark.parametrize("flag, verdict", [
    ("internal_only", "internal"), ("objection", "objection"), ("live_data", "live_data"),
])
def test_the_new_skip_rules(flag, verdict):
    got, _ = judge(answer(**{flag: True}))
    assert got["a"]["verdict"] == verdict
    assert judge(answer(**{flag: "true"}))[0]["a"]["verdict"] == "knowledge_gap"  # only a real yes counts


def test_internal_wins_even_when_the_data_seems_to_answer():
    assert judge(answer(internal_only=True, **SHIP))[0]["a"]["verdict"] == "internal"


def test_catalog_lines_say_which_colours_and_sizes_a_product_has():
    # A real false raise: "HikePro comes in which colours?" was judged missing while the JSON catalog lists them.
    text, _ = shop_knowledge()
    line = next(x for x in text.splitlines() if x.startswith("SKU-SN-TRK:"))
    assert "color có: den, trang, xam" in line and "size có: 38, 39" in line
    assert "SKU-SN-TRK-38-DEN" not in line or "chênh giá" in line  # per-variant stock stays out


def test_published_documents_can_be_left_out():
    _, ids = shop_knowledge(include_approved=False)
    assert not any(i.startswith("TEAMGAP-") for i in ids)


@pytest.mark.parametrize("over, tagged", [
    ({"agent_wrong": True, **SHIP, "answered_in_call": True}, True),  # corrected itself later: still seen
    ({"agent_wrong": True, **SHIP}, True),
    ({"agent_wrong": True}, True),  # a gap the agent also answered wrongly
    ({"agent_wrong": True, "about_shop": False}, False),
    ({"agent_wrong": "true", **SHIP}, False),
])
def test_a_wrong_reply_is_marked_apart_from_whether_the_data_is_missing(over, tagged):
    assert ("wrong_reply" in judge(answer(**over))[0]["a"]["tags"]) is tagged


@pytest.mark.parametrize("over, verdict", [({"objection": True}, "objection"), ({"needs_person": True}, "needs_human")])
def test_a_wrong_reply_is_kept_when_the_question_is_not_a_gap_for_another_reason(over, verdict):
    # A real miss: the customer haggled and asked for the combo price, the agent said it had none.
    got = judge(answer(agent_wrong=True, **over))[0]["a"]
    assert (got["verdict"], got["tags"]) == (verdict, ["wrong_reply"])
    assert scan([found(agent_wrong=True, **over)])[0]["verdict"] == verdict


def test_the_scan_also_keeps_a_wrong_reply_the_data_could_have_answered():
    wrong = found(data_source="VC-02", data_quote="Các ngành khác: 25.000đ nội thành", answered_in_call=True)
    assert scan([wrong]) == []
    [got] = scan([{**wrong, "agent_wrong": True}])
    assert (got["verdict"], got["tags"]) == ("answered", ["wrong_reply"])


def linked(same_as, *, new_same_as=None):
    body = {"results": [answer("a", same_as=same_as), answer("b")],
            "new_questions": [found(same_as=new_same_as)] if new_same_as else []}
    model = Model(json.dumps(body))
    questions = [{"id": "a", "question": "câu a"}, {"id": "b", "question": "câu b"}]
    verdicts, new = asyncio.run(review_call(model, TURNS, questions, KNOWLEDGE,
                                            earlier=[{"id": "123456789012345", "question": "câu cũ 0901234567"}]))
    return verdicts["a"]["same_as"], new, model.seen[0][1].content


def test_a_repeat_is_linked_only_to_a_question_the_model_was_shown():
    got, new, sent = linked("K1", new_same_as="b")
    assert got == "123456789012345" and new[0]["same_as"] == "b"
    assert '"K1"' in sent and "123456789012345" not in sent and "0901234567" not in sent
    assert linked("b")[0] == "b"
    for unknown in ("K9", "a", "123456789012345", None, 1):
        assert linked(unknown)[0] is None


def test_a_gap_the_model_calls_unclear_by_rule_is_not_raised_unless_it_is_about_health():
    assert judge(answer(rule="S-UNCLEAR"))[0]["a"]["verdict"] == "unclear"
    assert judge(answer(rule="S-UNCLEAR", health=True))[0]["a"]["verdict"] == "knowledge_gap"
    assert judge(answer(rule="S-CHAT"))[0]["a"]["verdict"] == "knowledge_gap"  # only that rule


def test_a_question_that_exists_only_because_the_agent_made_something_up_is_the_agents_fault():
    got = judge(answer(agent_invented=True, rule="S-INVENTED"))[0]["a"]
    assert (got["verdict"], got["tags"]) == ("agent_invented", ["unsupported_claim", "wrong_reply"])
    assert explain(got, load_rules())["action"] == "fix_agent"
    assert judge(answer(agent_invented=True, health=True))[0]["a"]["verdict"] == "knowledge_gap"
    assert judge(answer(agent_invented="true"))[0]["a"]["verdict"] == "knowledge_gap"
    assert scan([found(agent_invented=True)])[0]["verdict"] == "agent_invented"  # listed for fixing the agent


def test_a_question_that_came_back_asks_to_check_the_added_document():
    got = explain({"verdict": "in_data", "tags": []}, load_rules(), recurred=True)
    assert got["action"] == "fix_added"


def test_a_known_unknown_note_must_be_about_the_same_product():
    from core.backoffice.improve.gap_judge import _acknowledged
    text = ("[TEAMGAP-1] Câu hỏi đã duyệt\nMáy lọc Samsung AX40: hiện chưa có thông tin về việc máy có phát ozone hay không.\n\n"
            "[TEAMGAP-2] Câu hỏi đã duyệt\nNồi Lock&Lock 4L: hiện chưa có thông tin về việc dùng nấu cơm.")
    ids = {"TEAMGAP-1", "TEAMGAP-2"}
    other = {"known_unknown_source": "TEAMGAP-1", "known_unknown_quote": "hiện chưa có thông tin về việc máy có phát ozone",
             "missing": "Ghế Chicco lắp vừa Kia Morning 2018"}
    same = {"known_unknown_source": "TEAMGAP-2", "known_unknown_quote": "hiện chưa có thông tin về việc dùng nấu cơm",
            "missing": "Nồi Lock&Lock 4L có nấu cơm được không"}
    unnamed = {**same, "missing": "nồi này có nấu cơm được không"}
    assert _acknowledged(other, text, ids) is None
    assert _acknowledged(same, text, ids) == "TEAMGAP-2"
    assert _acknowledged(unnamed, text, ids) == "TEAMGAP-2"  # nothing named: the quote check alone decides
