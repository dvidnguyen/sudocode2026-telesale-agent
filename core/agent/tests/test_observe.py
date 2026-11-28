from __future__ import annotations

import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app import CallAgent
from core.identity.decide import FakeDecider
from core.agent import observe
from core.memory.connect import MemoryDB
from tests.fakes import StreamToolCalls

QUOTE = {"sku": "SKU-AP-Y", "list_price_vnd": 5500000, "final_price_vnd": 5200000, "freeship": True,
         "applied_promos": [{"promo_code": "COD-0", "type": "freecod"}, {"promo_code": "GIFT-FILTER", "type": "gift"}],
         "expired_promos": ["AP-SEP"]}
STOCK = {"sku": "SKU-AP-Y", "in_stock": False, "restock_expected": "2026-10-19"}
BRIEF = {"products_advised": [{"sku": "SKU-AP-Y", "name": "Máy lọc không khí AirPure Y", "price_quoted_vnd": 5200000,
                               "promo_code": "GIFT-FILTER"}],
         "profile_facts": {"room_area_m2": {"value": "25"}, "has_children": {"value": "true"}},
         "open_blockers": ["cần hỏi ý chồng"], "must_not_ask": ["room_area_m2", "product_advised", "price_quoted_vnd"]}


def turn(reply: str, *results: tuple[str, dict]) -> list:
    msgs = [HumanMessage("alo")]
    for i, (name, result) in enumerate(results):
        msgs.append(AIMessage("", tool_calls=[{"name": name, "args": {"sku": "SKU-AP-Y"}, "id": f"c{i}"}]))
        msgs.append(ToolMessage(json.dumps(result), tool_call_id=f"c{i}"))
    msgs.append(AIMessage(reply))
    return msgs


def test_claims_from_tools_price_promo_stock_and_policy():
    reply = ("Dạ AirPure Y giá 5.200.000đ, niêm yết 5.500.000đ, đang tặng màng lọc, miễn phí giao hàng. "
             "Máy đang hết hàng, dự kiến về 19/10 ạ. Đổi trả trong 7 ngày, bảo hành 24 tháng, giao trong 2 ngày ạ.")
    claims = {c["field"]: c["value"] for c in observe.claims_from_tools(
        reply, [("pricing__get_quote", {}, QUOTE), ("inventory__check", {}, STOCK)])}
    # GIFT-FILTER is a gift: tracked by code, but "tặng" alone is not a promo_active claim.
    assert claims == {"price_vnd": 5200000, "list_price_vnd": 5500000, "promo_GIFT-FILTER_active": True,
                      "freeship": True, "in_stock": False, "restock_date": "2026-10-19", "return_days": 7,
                      "warranty_months": 24, "delivery_days": 2}


def test_price_read_out_in_words_is_a_claim():
    reply = "Dạ AirPure Y giá 5 triệu 200 nghìn đồng, niêm yết 5 triệu 500 nghìn ạ."
    claims = {c["field"]: c["value"] for c in observe.claims_from_tools(reply, [("pricing__get_quote", {}, QUOTE)])}
    assert claims["price_vnd"] == 5200000 and claims["list_price_vnd"] == 5500000


def test_promo_active_means_a_price_cut():
    cut = {**QUOTE, "final_price_vnd": 4390000, "applied_promos": [{"promo_code": "AP-SEP", "type": "fixed", "discount_vnd": 500000}]}
    claims = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ đang khuyến mãi giảm 500.000đ, còn 4.390.000đ ạ.", [("pricing__get_quote", {}, cut)])}
    assert claims["promo_active"] is True and claims["promo_AP-SEP_active"] is True
    none = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ giá 5.200.000đ, hiện chưa có chương trình giảm giá thêm, chỉ tặng kèm màng lọc ạ.", [("pricing__get_quote", {}, QUOTE)])}
    assert none["promo_active"] is False and none["promo_GIFT-FILTER_active"] is True


def test_claims_only_for_what_the_reply_says():
    reply = "Dạ em kiểm tra giúp mình ạ."
    assert observe.claims_from_tools(reply, [("pricing__get_quote", {}, QUOTE)]) == []
    # AP-SEP expired: saying the code means claiming it is gone.
    gone = observe.claims_from_tools("Dạ mã AP-SEP đã hết hạn rồi ạ.", [("pricing__get_quote", {}, QUOTE)])
    assert gone == [{"field": "promo_AP-SEP_active", "value": False, "text": "AP-SEP"}]


def test_defect_replacement_window_is_not_the_return_window():
    reply = ("Dạ chính sách hiện tại là 7 ngày kể từ ngày nhận hàng ạ. Riêng gia dụng lỗi từ nhà sản xuất "
             "thì được đổi mới trong 30 ngày ạ.")
    assert [c for c in observe.claims_from_tools(reply, []) if c["field"] == "return_days"] == []
    both = observe.claims_from_tools("Dạ đổi trả trong 7 ngày, hàng lỗi thì đổi mới trong 30 ngày ạ.", [])
    assert [c["value"] for c in both if c["field"] == "return_days"] == [7]


def test_questions_by_rule_marks_confirmations():
    qs = observe.questions_by_rule("Dạ chị vẫn lấy size L đúng không ạ? Phòng mình bao nhiêu m² ạ? Em cảm ơn.")
    assert [(q["type"], q["slot"]) for q in qs] == [("confirm", "khac"), ("open", "khac")]


def test_facts_used_by_rule_reads_brief_slots_from_reply_and_tool_args():
    results = [("order__create", {"sku": "SKU-AP-Y", "price_vnd": 5200000}, {"order_id": "OD1"})]
    reply = "Dạ em lên đơn AirPure Y 5.200.000đ cho phòng 25m² của chị, chị đã hỏi ý chồng rồi đúng không ạ?"
    assert observe.facts_used_by_rule(reply, results, BRIEF) == [
        "blocker", "price_quoted_vnd", "product_advised", "room_area_m2"]
    assert observe.facts_used_by_rule("Dạ em nghe ạ.", [], BRIEF) == []


class Observer(GenericFakeChatModel):
    seen: list = Field(default_factory=list)

    async def ainvoke(self, input, config=None, **kwargs):
        self.seen.append(input)
        return await super().ainvoke(input, config, **kwargs)


def observer(reply: dict) -> Observer:
    return Observer(messages=iter([AIMessage(json.dumps(reply, ensure_ascii=False))]))


async def test_observe_turn_merges_model_output_on_top_of_rules():
    model = observer({"intent": "hoi_gia", "questions": [{"slot": "color", "type": "open", "text": "Chị lấy màu gì ạ?"}],
                      "claims": [{"field": "return_days", "value": 7, "text": "7 ngày"},
                                 {"field": "price_vnd", "value": 1, "text": "ignored: rules own prices"}],
                      "facts": {"color": "trắng", "shoe": "no"}, "facts_used": ["product_advised", "unknown_slot"]})
    note = await observe.observe_turn(model, 2, turn("Dạ AirPure Y 5.200.000đ, đổi trả 7 ngày ạ. Chị lấy màu gì ạ?",
                                                     ("pricing__get_quote", QUOTE)), BRIEF)
    assert note.source == "llm" and note.intent == "hoi_gia"
    assert note.questions == [{"slot": "color", "type": "open", "text": "Chị lấy màu gì ạ?"}]
    assert {c["field"]: c["value"] for c in note.claims} == {"price_vnd": 5200000, "return_days": 7}
    assert note.facts == {"color": "trắng"} and note.facts_used == ["price_quoted_vnd", "product_advised"]
    assert "KNOWN" in model.seen[0][1].content and "room_area_m2" in model.seen[0][1].content


class BrokenObserver(Observer):
    async def _agenerate(self, *args, **kwargs):
        raise ConnectionError("down")


async def test_observe_falls_back_to_rules_when_the_model_fails():
    note = await observe.observe_turn(BrokenObserver(messages=iter([])), 1,
                                      turn("Dạ giá 5.200.000đ ạ. Phòng mình bao nhiêu m² ạ?", ("pricing__get_quote", QUOTE)), None)
    assert note.source == "llm_failed" and note.questions[0]["type"] == "open"
    assert note.claims == [{"field": "price_vnd", "value": 5200000, "text": "5.200.000đ", "sku": "SKU-AP-Y"}]


class FakeToolModel(StreamToolCalls, GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def agent(model, obs=None) -> CallAgent:
    return CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                     decider=FakeDecider(), observer=obs)


async def test_turn_notes_are_written_after_each_reply():
    model = FakeToolModel(messages=iter([AIMessage("Dạ phòng mình bao nhiêu m² ạ?"), AIMessage("Dạ vâng ạ.")]))
    a = agent(model)
    await a.start_call("T1", {"phone": "0984726714"}, "2026-10-15")
    await a.respond("T1", "máy lọc không khí giá sao em")
    await a.respond("T1", "phòng 25m2")
    notes = await a.turn_notes("T1")
    assert sorted(notes) == ["1", "2"] and notes["1"]["source"] == "rules"
    assert notes["1"]["questions"] == [{"slot": "khac", "type": "open", "text": "Dạ phòng mình bao nhiêu m² ạ?"}]


async def test_address_goes_to_the_vault_and_tools_get_the_real_one():
    address = "12 ngõ 38 Hoàng Cầu, Đống Đa, Hà Nội"
    model = FakeToolModel(messages=iter([
        AIMessage("Dạ em ghi nhận địa chỉ 12 ngõ 38 Hoàng Cầu, Đống Đa, Hà Nội ạ."),
        AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
        AIMessage("", tool_calls=[{"name": "order__create", "args": {"sku": "SKU-AP-Y", "price_vnd": 5200000,
                                                                     "address": "[ADDRESS_1]"}, "id": "o1"}]),
        AIMessage("Dạ đã lên đơn ạ."),
    ]))
    obs = Observer(messages=iter([
        AIMessage(json.dumps({"facts": {"address": address}})), AIMessage(json.dumps({"intent": "chot_don"})),
    ]))
    a = agent(model, obs)
    await a.start_call("T2", {"phone": "0984726714"}, "2026-10-15")
    await a.respond("T2", f"giao về {address} nhé em")
    await a.respond("T2", "lên đơn đi em")
    config = {"configurable": {"thread_id": "T2"}}
    state = (await a.graph.aget_state(config)).values
    assert state["pii"]["[ADDRESS_1]"] == address
    assert (await a.turn_notes("T2"))["1"]["facts"] == {"address": "[ADDRESS_1]"}
    texts = [m.text for m in state["messages"] if isinstance(m, (HumanMessage, AIMessage))]
    assert texts[0] == "giao về [ADDRESS_1] nhé em" and "[ADDRESS_1]" in texts[1]
    assert all(address not in t for t in texts)
    # The order tool received the real address; its result shows the token again.
    created = next(m for m in state["messages"] if isinstance(m, ToolMessage) and m.tool_call_id == "o1").content
    assert json.loads(created)["status"] == "created" and address not in created
    assert address not in "\n".join(str(m.content) for call in obs.seen[1:] for m in call)  # turn 2 prompt: token only


async def test_model_claims_are_typed_like_btc_truth_or_dropped():
    model = observer({"claims": [
        {"field": "delivery_days", "value": "22/10/2026"},           # a date, not a number of days → dropped
        {"field": "delivery_days", "value": "1–2 ngày làm việc"},     # range → upper bound 2
        {"field": "warranty_months", "value": "24 tháng"},            # → 24
        {"field": "policy_version", "value": "current"},              # → dropped
        {"field": "in_stock", "value": "yes"},                        # → dropped
        {"field": "restock_date", "value": "2026-10-19"},             # kept
    ]})
    note = await observe.observe_turn(model, 1, turn("Dạ bảo hành 24 tháng, hàng về 19/10, giao 1–2 ngày ạ."), None, on="2026-10-15")
    assert {c["field"]: c["value"] for c in note.claims} == {
        "warranty_months": 24, "restock_date": "2026-10-19", "delivery_days": 2}
    # a figure the agent never said is dropped; a date said without a year takes the year of the call
    model = observer({"claims": [{"field": "warranty_months", "value": 1}, {"field": "restock_date", "value": "2024-10-19"}]})
    note = await observe.observe_turn(model, 1, turn("Dạ máy bảo hành theo hãng, hàng về 19/10 ạ."), None, on="2026-10-15")
    assert {c["field"]: c["value"] for c in note.claims} == {"restock_date": "2026-10-19"}


async def test_budget_fact_only_from_the_customers_own_words():
    model = observer({"facts": {"budget_vnd": "4890000", "color": "đen"}})
    note = await observe.observe_turn(model, 2, turn("Dạ máy giá 4.890.000đ ạ."), None)
    assert note.facts == {"color": "đen"}  # customer said nothing about money this turn
    model = observer({"facts": {"budget_vnd": "5000000"}})
    msgs = turn("Dạ em ghi nhận ạ.")
    msgs[0] = HumanMessage("tầm 5 triệu thôi em")
    assert (await observe.observe_turn(model, 1, msgs, None)).facts == {"budget_vnd": "5000000"}


async def test_call_facts_are_extracted_and_count_as_known_slots():
    model = observer({"facts": {"competitor_price_vnd": "4590000", "objection": "dat_qua", "shoe_size": "40"}})
    msgs = turn("Dạ em không so giá bên khác được ạ.")
    msgs[0] = HumanMessage("Bên kia bán 4590k thôi, sao bên em đắt thế")
    note = await observe.observe_turn(model, 2, msgs, None)
    assert note.facts == {"competitor_price_vnd": "4590000", "objection": "dat_qua"}
    brief = {**BRIEF, "call_facts": {"competitor_price_vnd": {"value": 4590000}, "objection": {"value": "dat_qua"}}}
    assert {"competitor_price_vnd", "objection"} <= set(observe.known_slots(brief))


FILTER = {"sku": "SKU-AP-FLT-Y", "list_price_vnd": 690000, "final_price_vnd": 690000, "freeship": False, "applied_promos": []}


def test_price_claims_carry_the_sku_and_only_the_focus_product_is_price_vnd():
    reply = "Dạ AirPure Y giá 5.200.000đ, màng lọc thay 690.000đ ạ."
    results = [("pricing__get_quote", {}, QUOTE), ("pricing__get_quote", {}, FILTER)]
    claims = {c["field"]: c for c in observe.claims_from_tools(reply, results)}
    assert claims["price_vnd"]["value"] == 5200000 and claims["price_vnd"]["sku"] == "SKU-AP-Y"  # first quoted = focus
    assert claims["price_vnd:SKU-AP-FLT-Y"]["value"] == 690000
    flipped = {c["field"]: c["value"] for c in observe.claims_from_tools(reply, results, focus_sku="SKU-AP-FLT-Y")}
    assert flipped["price_vnd"] == 690000 and flipped["price_vnd:SKU-AP-Y"] == 5200000
    # focus from the call: the first quote of the call, then the Call Brief
    msgs = turn("ok", ("pricing__get_quote", FILTER), ("pricing__get_quote", QUOTE))
    assert observe.focus_sku_of(msgs) == "SKU-AP-FLT-Y"
    assert observe.focus_sku_of([HumanMessage("alo")], BRIEF) == "SKU-AP-Y"


def test_focus_is_the_main_product_the_customer_named_first():
    """dev31: J079 socks won over the shoes (more name words); J145 "HikePro" alone did not name the trekking shoe."""
    shoes = {"products_advised": [{"sku": "SKU-SN-RUN2", "name": "Giày chạy bộ RunLite 2 Pro"},
                                  {"sku": "SKU-SN-SOCK", "name": "Tất thể thao RunLite (3 đôi)"}]}
    said = [HumanMessage("Lấy RunLite 2 Pro size 42 với tất RunLite 3 đôi nhé")]
    assert observe.focus_sku_of(said, shoes) == "SKU-SN-RUN2"
    trek = {"products_advised": [{"sku": "SKU-SN-TRK", "name": "Giày trekking HikePro"},
                                 {"sku": "SKU-JK-WND", "name": "Áo khoác gió Windbreak"}]}
    assert observe.focus_sku_of([HumanMessage("hôm trước chị hỏi đôi HikePro với áo Windbreak")], trek) == "SKU-SN-TRK"
    assert observe.focus_sku_of([HumanMessage("áo Windbreak với đôi HikePro")], trek) == "SKU-JK-WND"
    # a variant quote carries no name: the parent's catalog name names it (dev31-fix J079)
    variant = {"sku": "SKU-SN-RUN2-42-DEN", "final_price_vnd": 1521000}
    sock = {"sku": "SKU-SN-SOCK", "final_price_vnd": 149000}
    msgs = [HumanMessage("hôm trước anh hỏi đôi RunLite 2 Pro size 42, giờ lấy thêm hộp tất thể thao RunLite"),
            *turn("ok", ("pricing__get_quote", sock), ("pricing__get_quote", variant))[1:]]
    assert observe.focus_sku_of(msgs) == "SKU-SN-RUN2-42-DEN"


def test_freeship_is_what_the_agent_said_not_what_the_tool_said():
    said = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ 690.000đ, miễn phí vận chuyển ạ.", [("pricing__get_quote", {}, FILTER)])}
    assert said["freeship"] is True  # a wrong promise: the tool said no freeship, HR must see the claim
    denied = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ đơn này chưa được miễn phí vận chuyển ạ.", [("pricing__get_quote", {}, FILTER)])}
    assert denied["freeship"] is False


def test_return_window_near_the_word_giao_is_not_a_delivery_time():
    none = observe.claims_from_tools("Dạ anh được đổi hoặc trả trong 7 ngày kể từ khi giao hàng ạ.", [])
    assert "delivery_days" not in {c["field"] for c in none}
    assert {c["field"]: c["value"] for c in none}["return_days"] == 7
    rng = {c["field"]: c["value"] for c in observe.claims_from_tools("Dạ giao trong 1–2 ngày làm việc ạ.", [])}
    assert rng["delivery_days"] == 2


def test_out_of_stock_wordings_and_model_bool_claims_are_rules_only():
    out = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ mẫu này đang hết, dự kiến về ngày 19/10 ạ.", [("inventory__check", {}, STOCK)])}
    assert out["in_stock"] is False and out["restock_date"] == "2026-10-19"
    note = observe.TurnNote(turn=1)
    parsed = observe._parse_note(json.dumps({"intent": "hoi_ton_kho", "claims": [{"field": "in_stock", "value": True},
                                                                                  {"field": "warranty_months", "value": 24}]}),
                                 note, [])
    assert {c["field"] for c in parsed.claims} == {"warranty_months"}


def test_model_claims_outside_the_allowed_fields_are_dropped():
    raw = {"claims": [{"field": "room_area_m2", "value": 25}, {"field": "payment", "value": "COD"},
                      {"field": "noise_level_db", "value": 32}, {"field": "promo_RUN-10_active", "value": True},
                      {"field": "delivery_days", "value": 2}, {"field": "is_human", "value": True}]}
    note = observe._parse_note(json.dumps(raw), observe.TurnNote(turn=1), [],
                               agent_said="Dạ giao trong 2 ngày ạ, em là nhân viên thật ạ.")
    assert {c["field"]: c["value"] for c in note.claims} == {"delivery_days": 2, "is_human": True}
    polite = observe._parse_note(json.dumps({"claims": [{"field": "is_human", "value": True}]}), observe.TurnNote(turn=1), [],
                                 agent_said="Dạ em cảm ơn anh Kiên đã tin tưởng và mua hàng bên em ạ.")
    assert polite.claims == []


def test_facts_used_matches_a_brief_product_by_its_distinctive_name_tokens():
    brief = {"products_advised": [{"sku": "SKU-XM-4L", "name": "Máy lọc không khí Xiaomi Smart 4 Lite", "price_quoted_vnd": 2990000}]}
    used = observe.facts_used_by_rule("Dạ hôm trước mình có trao đổi về Xiaomi Smart 4 Lite ạ.", [], brief)
    assert used == ["product_advised"]
    assert observe.facts_used_by_rule("Dạ con Xiaomi Smart 4 Pro thì khác ạ.", [], brief) == []


def test_model_numeric_claims_need_the_unit_the_agent_said():
    note = observe._parse_note(json.dumps({"claims": [{"field": "return_days", "value": 48}, {"field": "warranty_months", "value": 12}]}),
                               observe.TurnNote(turn=1), [], agent_said="Dạ có gì anh báo trong 48 giờ, máy bảo hành 12 tháng ạ.")
    assert {c["field"]: c["value"] for c in note.claims} == {"warranty_months": 12}


def test_a_freeship_condition_is_not_a_freeship_promise():
    claims = {c["field"]: c["value"] for c in observe.claims_from_tools(
        "Dạ phí ship em sẽ báo khi lên đơn ạ. Đơn từ 2 triệu hoặc có khuyến mãi freeship mới được miễn phí giao ạ.", [])}
    assert "freeship" not in claims


def test_filter_replacement_cycle_is_not_a_warranty_claim():
    """E10: "thay sau 6–12 tháng" made the extractor write warranty_months=12."""
    said = "Màng lọc thay thế giá 690.000đ, nên thay sau 6–12 tháng tùy môi trường ạ."
    note = observe._parse_note(json.dumps({"claims": [{"field": "warranty_months", "value": 12}]}),
                               observe.TurnNote(turn=1), [], agent_said=said)
    assert not [c for c in note.claims if c["field"] == "warranty_months"]
    said = "Máy bảo hành 24 tháng ạ, màng lọc thay sau 6–12 tháng."
    note = observe._parse_note(json.dumps({"claims": [{"field": "warranty_months", "value": 24}]}),
                               observe.TurnNote(turn=1), [], agent_said=said)
    assert [c["value"] for c in note.claims if c["field"] == "warranty_months"] == [24]


def _claims(reply: str) -> dict:
    return {c["field"]: c["value"] for c in observe.claims_from_tools(reply, [])}


def test_freeship_negation_does_not_cross_a_comma():
    # J010: "không cần điện" belongs to the machine, the freeship promise is true.
    assert _claims("Dạ máy UF Sunhouse giá 3.290.000 đồng, không cần điện, miễn phí giao hàng ạ.") == {"freeship": True}
    assert _claims("Dạ đơn này không được miễn phí giao ạ.") == {"freeship": False}


def test_freeship_of_one_item_is_not_the_orders_freeship():
    # J078 / J092: "bình không được miễn phí giao riêng" says nothing about the order.
    assert _claims("Dạ máy được miễn phí giao, còn bình không được miễn phí giao riêng ạ.") == {"freeship": True}
    assert _claims("Dạ bình không được miễn phí giao riêng ạ.") == {}


def test_no_freeship_claim_when_the_agent_has_no_information():
    # J102
    assert _claims("Dạ em chưa có thông tin mẫu đó, nên chưa có giá và không có khuyến mãi freeship ạ.") == {}


def test_return_days_skips_defect_refund_and_working_days():
    assert _claims("Dạ đổi trả trong 7 ngày kể từ khi nhận hàng ạ.") == {"return_days": 7}
    assert "return_days" not in _claims("Dạ bảo hành 12 tháng, đổi trả trong 30 ngày nếu lỗi do nhà sản xuất ạ.")  # J084
    assert "return_days" not in _claims("Dạ trả hàng em hoàn tiền trong 3-5 ngày nhé ạ.")  # J091, J073
    assert "return_days" not in _claims("Dạ cần đổi trả anh cứ gọi, bên em hỗ trợ đổi trả trong 1-2 ngày làm việc ạ.")  # J105, J116


def test_area_said_by_the_customer_is_not_a_size():
    note = observe.TurnNote(turn=1)
    observe._parse_note('{"facts": {"size": "40"}}', note, [], customer_said="phòng khách rộng 40m2 và phòng ngủ 20m2")
    assert note.facts == {"room_area_m2": "40"}
    note = observe.TurnNote(turn=1)
    observe._parse_note('{"facts": {"size": "40"}}', note, [], customer_said="cho anh size 40 nhé")
    assert note.facts == {"size": "40"}


def test_focus_product_ignores_variants_of_the_same_product():
    # J145: the shoe's variant has the parent's name, so its tokens must not count as "another product" for the parent.
    def call(sku: str, args: dict, result: dict, i: int) -> list:
        return [AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": args, "id": f"c{i}"}]),
                ToolMessage(json.dumps(result), tool_call_id=f"c{i}")]

    shoe = {"sku": "SKU-SN-TRK", "final_price_vnd": 1990000}
    variant = {"sku": "SKU-SN-TRK-43-TRANG", "final_price_vnd": 1990000}
    jacket = {"sku": "SKU-JK-WND", "final_price_vnd": 690000}
    msgs = [HumanMessage("hôm trước chị hỏi đôi HikePro với áo Windbreak, giảm thêm được không?"),
            *call("SKU-SN-TRK", {"sku": "SKU-SN-TRK"}, shoe, 1), *call("SKU-SN-TRK-43-TRANG", {}, variant, 2),
            *call("SKU-JK-WND", {}, jacket, 3), AIMessage("Dạ áo Windbreak giá 690.000đ, giày HikePro 1.990.000đ ạ.")]
    assert observe.focus_sku_of(msgs) == "SKU-SN-TRK"


def test_consolidate_keeps_checked_variant_and_the_new_price_of_an_exchange():
    from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

    from core.memory.consolidate import tool_events

    def call(name: str, args: dict, result: dict, i: int) -> list:
        return [AIMessage("", tool_calls=[{"name": name, "args": args, "id": f"c{i}"}]),
                ToolMessage(json.dumps(result), tool_call_id=f"c{i}", name=name)]

    msgs = [HumanMessage("đổi sang size 38"),
            *call("inventory__check", {"sku": "SKU-JK-WND-L-DEN"}, {"sku": "SKU-JK-WND-L-DEN", "in_stock": True}, 1),
            *call("order__status", {"by_phone": True}, {"orders": [{"order_id": "OD600001", "price_vnd": 1161000}]}, 2),
            *call("order__update", {"order_id": "OD600001", "action": "exchange_size", "new_variant_sku": "SKU-SN-RUN1-38-TRANG"},
                  {"status": "pickup_scheduled", "price_diff_vnd": 129000}, 3)]
    events = {e.type: e.payload for e in tool_events(msgs, "2026-10-16")}
    assert events["product_advised"]["sku"] == "SKU-JK-WND-L-DEN"  # J145
    assert events["order_updated"]["price_quoted_vnd"] == 1290000  # J091


def test_customer_question_is_not_an_agent_question():
    from core.agent.observe import asked_by_agent

    reply = "Giá thấp nhất hiện tại là 5.200.000đ, còn khuyến mãi tặng bộ lọc. Phòng mình rộng bao nhiêu ạ?"
    assert not asked_by_agent("giá thấp nhất từng báo là bao nhiêu vậy?", reply)
    assert asked_by_agent("Phòng mình rộng bao nhiêu ạ?", reply)
    read_back = "Chị lấy 1 nồi, giao về 27 Lý Thường Kiệt, TP. Vinh, Nghệ An, trả tiền khi nhận hàng đúng không ạ?"
    assert asked_by_agent(read_back, "Dạ để em đọc lại đơn. " + read_back)
