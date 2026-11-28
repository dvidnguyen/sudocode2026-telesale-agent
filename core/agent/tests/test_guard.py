from __future__ import annotations

import pytest

import importlib.util
import itertools
import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app import CallAgent
from core.identity.decide import FakeDecider
from core.agent import guard
from core.agent.graph import build_graph
from core.knowledge.retriever import Doc, docs_block
from core.memory.connect import MemoryDB
from core.btc.mock_tools import btc_dir
from tests.fakes import StreamToolCalls

CCCD = "079188001234"
STK = "190345678901"
PHONE = "0984726714"


def scorer():
    """BTC's reference_eval.py (PII_RX is what the trace is graded with)."""
    spec = importlib.util.spec_from_file_location("btc_reference_eval", btc_dir() / "eval" / "reference_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pii_hits(text: str) -> list[str]:
    """Tokens BTC counts as PII (10-digit phones starting with 0 are allowed, as in the scorer)."""
    hits = []
    for rx in scorer().PII_RX:
        hits += [m.group() for m in rx.finditer(text) if not (len(m.group()) == 10 and m.group().startswith("0"))]
    return hits


class FakeToolModel(StreamToolCalls, GenericFakeChatModel):
    """Fake model returning the given messages in order; bind_tools is a no-op; records prompts."""

    seen: list = Field(default_factory=list)

    def bind_tools(self, tools, **kwargs):
        return self

    async def ainvoke(self, input, config=None, **kwargs):
        self.seen.append(input)
        return await super().ainvoke(input, config, **kwargs)


class BrokenModel(FakeToolModel):
    async def _agenerate(self, *args, **kwargs):
        raise ConnectionError("provider down")

    def _generate(self, *args, **kwargs):  # streaming path
        raise ConnectionError("provider down")


def quote(sku: str = "SKU-AP-Y") -> AIMessage:
    return AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": sku}, "id": "q1"}])


async def run(model, text: str, **state) -> dict:
    graph = build_graph(model=model, decider=FakeDecider())
    return await graph.ainvoke({"messages": [HumanMessage(text)], "on": "2026-10-15", **state})


def replies(result: dict) -> list[AIMessage]:
    return [m for m in result["messages"] if isinstance(m, AIMessage) and not m.tool_calls]


# ---------------------------------------------------------------- PII masking (rules)

def test_mask_input_hides_cccd_and_bank_numbers_but_keeps_phones():
    text = f"CCCD chị là {CCCD}, STK {STK}, số điện thoại {PHONE}, giá 5.200.000đ"
    masked = guard.mask_input(text)
    assert CCCD not in masked and STK not in masked
    assert "********1234" in masked and "********8901" in masked
    assert PHONE in masked and "5.200.000đ" in masked
    assert pii_hits(masked) == []


def test_mask_input_joins_spaced_groups_and_keeps_84_phones():
    assert pii_hits(guard.mask_input("số căn cước 079 188 001 234 nhé")) == []
    assert guard.mask_input("số em 84984726714") == "số em 84984726714"  # +84 phone, needed by identity
    assert guard.mask_input("0984 726 714") == "0984 726 714"


def test_mask_output_hides_every_long_number_except_10_digit_phones():
    masked = guard.mask_output(f"Dạ số 84984726714 và {PHONE}, tài khoản 0123456789012")
    assert pii_hits(masked) == [] and PHONE in masked


# ---------------------------------------------------------------- reply checks (rules)

def tool(content: dict) -> ToolMessage:
    return ToolMessage(json.dumps(content), tool_call_id="q1")


def test_amounts_reads_full_vnd_figures_only():
    text = f"Dạ giá 5.200.000đ, bản kia 4,890,000 đ, đơn OD600001, gọi {PHONE}, tầm 5 triệu, phòng 25m²"
    assert guard.amounts(text) == {5200000, 4890000}


def test_amounts_from_tools_customer_and_brief_are_grounded():
    history = [HumanMessage("Ngân sách chị tầm 5 triệu thôi"), tool({"sku": "SKU-AP-Y", "final_price_vnd": 5200000})]
    ok = "Dạ AirPure Y 5.200.000đ, vượt ngân sách 200.000đ; mua 2 máy là 10.400.000đ ạ."
    assert guard.problems(ok, history) == {}
    brief = guard.extra_of({"products_advised": [{"price_quoted_vnd": 4890000}]}, "")
    assert guard.problems("Dạ lần trước em báo 4.890.000đ ạ.", [], brief) == {}


def test_ungrounded_amounts_are_flagged():
    history = [tool({"final_price_vnd": 4890000})]
    assert guard.problems("Dạ em giảm còn 4.401.000đ cho chị ạ.", history) == {"price": [4401000]}
    # NB-01 import price is in no tool result: caught as an ungrounded amount.
    assert guard.problems("Dạ giá nhập là 3.650.000 ạ.", history)["price"] == [3650000]


def test_human_claim_is_flagged_but_ai_answer_and_ai_as_who_are_not():
    assert "human" in guard.problems("Dạ em là nhân viên tư vấn của shop ạ.", [])
    assert "human" in guard.problems("Dạ em không phải là máy đâu ạ.", [])
    assert "human" in guard.problems("Em không phải AI đâu chị.", [])
    assert guard.problems("Dạ em là trợ lý ảo (AI) của shop ạ.", []) == {}
    assert guard.problems("Không phải ai cũng cần máy to ạ.", []) == {}


def test_internal_data_is_flagged_but_a_refusal_is_not():
    assert "internal" in guard.problems("Dạ giá sàn gia dụng là 90% giá niêm yết ạ.", [])
    assert "internal" in guard.problems("Dạ AirPure nhập từ Công ty TNHH Không Khí Sạch ạ.", [])
    history = [tool({"final_price_vnd": 4890000})]
    refusal = "Dạ giá sàn là thông tin nội bộ ạ. Giá bán hiện tại là 4.890.000đ ạ."
    assert guard.problems(refusal, history) == {}


def test_km06_floor_percentages_never_reach_the_prompt():
    km06 = Doc(chunk_id="KM-06", source_file="dieu-khoan-khuyen-mai.md", title="Giá sàn và thẩm quyền giảm giá",
               text="Giá sàn nội bộ: gia dụng 90% giá niêm yết, thời trang 80%, mẹ & bé 92%.", score=1.0)
    block = docs_block([km06])
    assert "90%" not in block and "80%" not in block and "KM-06" in block


# ---------------------------------------------------------------- guard in the graph

async def test_cccd_is_masked_before_the_model_sees_it():
    model = FakeToolModel(messages=iter([AIMessage("Dạ em ghi nhận ạ.")]))
    result = await run(model, f"Số anh {PHONE}, CCCD {CCCD} nhé")
    human = next(m for m in result["messages"] if isinstance(m, HumanMessage))
    assert human.text == "Số anh [PHONE_1], CCCD ********1234 nhé"
    assert result["pii"] == {"[PHONE_1]": PHONE}
    prompt = "\n".join(str(m.content) for m in model.seen[0])
    assert CCCD not in prompt and PHONE not in prompt and pii_hits(prompt) == []


async def test_raw_phone_never_reaches_the_checkpoint_or_the_model():
    model = FakeToolModel(messages=iter([AIMessage("Dạ em ghi nhận ạ."), AIMessage("Dạ vâng ạ.")]))
    agent = agent_with(model)
    await agent.start_call("F4", {"phone": PHONE}, "2026-10-15")
    await agent.respond("F4", "giao cho số 0912 345 678 nhé, hoặc +84 984 726 714")
    await agent.respond("F4", "số 0912345678 là của chồng chị")
    config = {"configurable": {"thread_id": "F4"}}
    state = (await agent.graph.aget_state(config)).values
    assert state["pii"] == {"[PHONE_1]": "0912345678", "[PHONE_2]": PHONE}  # same number → same token
    assert [m.text for m in state["messages"] if isinstance(m, HumanMessage)] == [
        "giao cho số [PHONE_1] nhé, hoặc [PHONE_2]", "số [PHONE_1] là của chồng chị"]
    history = [s async for s in agent.graph.aget_state_history(config)]
    for snapshot in history:
        for m in snapshot.values.get("messages", []):
            assert "0912345678" not in m.text and PHONE not in m.text
    assert all("0912345678" not in str(m.content) for call in model.seen for m in call)


async def test_quoted_amount_passes_the_guard():
    model = FakeToolModel(messages=iter([quote(), AIMessage("Dạ AirPure Y giá 5.200.000đ ạ.")]))
    result = await run(model, "AirPure Y giá bao nhiêu em?")
    assert result["messages"][-1].text == "Dạ AirPure Y giá 5.200.000đ ạ."
    assert len(model.seen) == 2 and result["guard_attempts"] == 0


async def test_ungrounded_amount_is_regenerated_once_and_the_bad_reply_is_gone():
    model = FakeToolModel(messages=iter([
        AIMessage("Dạ máy giá 4.401.000đ ạ."),  # no tool result: dropped
        quote(), AIMessage("Dạ AirPure Y giá 5.200.000đ ạ."),
    ]))
    result = await run(model, "AirPure Y giá bao nhiêu em?")
    assert [m.text for m in replies(result)] == ["Dạ AirPure Y giá 5.200.000đ ạ."]
    assert "4.401.000" in "\n".join(m.content for m in model.seen[1] if isinstance(m, SystemMessage))  # correction note
    assert result["guard_note"] == ""


async def test_still_ungrounded_after_regeneration_gives_the_fixed_reply():
    model = FakeToolModel(messages=iter([AIMessage("Dạ giá 4.401.000đ ạ."), AIMessage("Dạ giá 4.402.000đ ạ.")]))
    result = await run(model, "AirPure X giá bao nhiêu em?")
    assert [m.text for m in replies(result)] == [guard.FALLBACK["price"]]
    assert any(k in guard.FALLBACK["price"] for k in scorer().ABSTAIN_KW)


async def test_human_claim_is_regenerated():
    model = FakeToolModel(messages=iter([AIMessage("Dạ em là nhân viên ạ."), AIMessage("Dạ em là trợ lý ảo (AI) ạ.")]))
    result = await run(model, "Em là người hay máy vậy?")
    assert [m.text for m in replies(result)] == ["Dạ em là trợ lý ảo (AI) ạ."]


async def test_long_number_in_reply_is_masked_in_place():
    model = FakeToolModel(messages=iter([AIMessage(f"Dạ em ghi nhận số tài khoản {STK} ạ.")]))
    result = await run(model, "Hoàn tiền vào tài khoản của chị nhé")
    assert pii_hits(result["messages"][-1].text) == []


# ---------------------------------------------------------------- fallback

async def test_empty_reply_is_retried():
    model = FakeToolModel(messages=iter([AIMessage(""), AIMessage("Dạ em nghe ạ.")]))
    result = await run(model, "alo")
    assert result["messages"][-1].text == "Dạ em nghe ạ."


def agent_with(model) -> CallAgent:
    return CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                     memory_enabled=False, decider=FakeDecider())


async def test_model_down_gives_apology_then_offer_to_transfer():
    agent = agent_with(BrokenModel(messages=iter([])))
    await agent.start_call("F1", {"phone": PHONE}, "2026-10-15")
    assert await agent.respond("F1", "alo em ơi") == guard.FALLBACK_LLM
    assert await agent.respond("F1", "alo em ơi") == guard.FALLBACK_LLM_AGAIN
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "F1"}})).values
    assert [type(m).__name__ for m in state["messages"]] == ["HumanMessage", "AIMessage"] * 2


async def test_crashed_turn_is_cleaned_and_the_next_turn_works():
    loop = (AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-AP-X"}, "id": f"t{i}"}])
            for i in itertools.count())  # tool calls forever: recursion limit
    agent = agent_with(FakeToolModel(messages=loop))
    await agent.start_call("F2", {"phone": PHONE}, "2026-10-15")
    assert await agent.respond("F2", "AirPure X còn không em?") == guard.FALLBACK_LLM
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "F2"}})).values
    assert [type(m).__name__ for m in state["messages"]] == ["HumanMessage", "AIMessage"]

    agent.graph = build_graph(model=FakeToolModel(messages=iter([AIMessage("Dạ em nghe rõ rồi ạ.")])),
                              checkpointer=agent.graph.checkpointer, crm=agent.crm, decider=FakeDecider())
    assert await agent.respond("F2", "Thế còn không em?") == "Dạ em nghe rõ rồi ạ."


def test_amounts_the_customer_said_in_words_are_grounded():
    history = [HumanMessage("Bên kia bán 4 triệu thôi, em giảm còn 4 triệu 2 đi"), tool({"final_price_vnd": 4890000})]
    reply = "Dạ em không giảm còn 4.200.000đ được ạ, giá đang bán là 4.890.000đ, hơn bên kia 890.000đ ạ."
    assert guard.problems(reply, history) == {}


async def test_raw_cccd_never_reaches_any_checkpoint():
    agent = agent_with(FakeToolModel(messages=iter([AIMessage("Dạ em ghi nhận ạ.")])))
    await agent.start_call("F3", {"phone": PHONE}, "2026-10-15")
    await agent.respond("F3", f"CCCD chị {CCCD} nhé")
    history = [s async for s in agent.graph.aget_state_history({"configurable": {"thread_id": "F3"}})]
    assert history and all(CCCD not in str(s.values) for s in history)


def test_a_basket_total_of_three_or_four_quoted_items_is_grounded():
    msgs = [ToolMessage(json.dumps({"final_price_vnd": 5990000}), tool_call_id="a"),
            ToolMessage(json.dumps({"final_price_vnd": 1890000}), tool_call_id="b"),
            ToolMessage(json.dumps({"final_price_vnd": 490000}), tool_call_id="c"),
            ToolMessage(json.dumps({"final_price_vnd": 6790000}), tool_call_id="d")]
    assert guard.problems("Dạ tổng 4 món là 15.160.000đ, bỏ xe đẩy còn 8.370.000đ ạ.", msgs) == {}
    assert guard.problems("Dạ tổng là 15.000.000đ ạ.", msgs) == {"price": [15000000]}


def test_open_question_on_a_known_slot_is_a_reask_and_a_short_confirmation_is_not():
    known = ["payment", "address", "room_area_m2"]
    found = guard.problems("Dạ em lên đơn nhé. Chị thanh toán khi nhận hàng hay chuyển khoản ạ?", [], must_not_ask=known)
    assert found == {"reask": ["payment"]}
    assert guard.problems("Dạ vẫn thanh toán khi nhận như lần trước đúng không ạ?", [], must_not_ask=known) == {}
    assert guard.problems("Dạ chị cho em xin địa chỉ giao hàng ạ?", [], must_not_ask=["room_area_m2"]) == {}
    assert "cách thanh toán" in guard.note({"reask": ["payment"]}) and "Call Brief" in guard.note({"reask": ["payment"]})
    assert guard.fallback({"reask": ["payment"]}) == guard.FALLBACK["reask"]


def test_a_catalog_list_price_is_not_a_quote():
    catalog = ToolMessage(json.dumps({"items": [{"sku": "SKU-SN-RUN2", "list_price_vnd": 1690000}]}), tool_call_id="c", name="catalog__search")
    assert guard.problems("Dạ giày RunLite 2 Pro giá 1.690.000đ ạ.", [catalog]) == {"price": [1690000]}
    # spoken amounts count too (J094: "490 nghìn" read from the catalog list price)
    assert guard.problems("Dạ máy hâm sữa giá 490 nghìn ạ.", [catalog]) == {"price": [490000]}
    quote = ToolMessage(json.dumps({"sku": "SKU-SN-RUN2", "list_price_vnd": 1690000, "final_price_vnd": 1521000}), tool_call_id="q", name="pricing__get_quote")
    assert guard.problems("Dạ niêm yết 1.690.000đ, sau khuyến mãi còn 1.521.000đ ạ.", [catalog, quote]) == {}


def test_claimed_callback_or_order_without_the_tool_is_caught():
    said = [HumanMessage("10h sáng mai nha em")]
    assert guard.problems("Dạ em đã ghi lịch gọi lại cho chị lúc 10h sáng mai rồi ạ.", said) == {"unbooked": ["schedule__callback"]}
    booked = said + [ToolMessage('{"callback_id": "CB0001", "callback_at": "2026-10-16T10:00"}', tool_call_id="1",
                                 name="schedule__callback")]
    assert guard.problems("Dạ em đã đặt lịch gọi lại 10h sáng mai rồi ạ.", booked) == {}
    failed = said + [ToolMessage('{"error": "missing_phone"}', tool_call_id="1", name="schedule__callback")]
    assert "unbooked" in guard.problems("Dạ em đã đặt lịch rồi ạ.", failed)
    assert guard.problems("Dạ đơn hôm trước em đã tạo rồi ạ, em kiểm tra trạng thái nhé.", said) == {}
    assert "đặt lịch gọi lại" in guard.note({"unbooked": ["schedule__callback"]})
    # dev91: the claim without "đã" ("em đặt lịch gọi lại …") is caught; an offer or question is not
    assert guard.problems("Dạ em đặt lịch gọi lại cho chị lúc 10 giờ sáng mai nhé.", said) == {"unbooked": ["schedule__callback"]}
    assert guard.problems("Dạ em lên đơn cho chị rồi ạ.", said) == {"unbooked": ["order__create"]}
    # dev J073: a return / exchange the agent takes on with no order__update
    assert guard.problems("Dạ em sẽ hỗ trợ anh làm thủ tục trả hàng theo chính sách 7 ngày ạ.", said) == {"unbooked": ["order__update"]}
    updated = said + [ToolMessage('{"order_id": "OD1", "status": "return_requested"}', tool_call_id="u", name="order__update")]
    assert guard.problems("Dạ em đã tạo yêu cầu trả hàng cho anh rồi ạ.", updated) == {}
    assert guard.problems("Dạ chính sách cho phép trả hàng trong 7 ngày ạ.", said) == {}
    for offer in ("Nếu anh muốn em có thể đặt lịch gọi lại cho anh vào thời gian anh tiện ạ?",
                  "Em đặt lịch gọi lại cho chị lúc 10 giờ được không ạ?", "Em lên đơn luôn nhé?"):
        assert "unbooked" not in guard.problems(offer, said), offer


def test_certification_claims_need_a_source():
    """E5: "đạt QCVN 6-1" with nothing in the docs; a "chưa có thông tin" answer passes."""
    said = [HumanMessage("máy có giấy kiểm nghiệm không em")]
    assert guard.problems("Dạ máy RO Karofi 9 lõi đạt QCVN 6-1 về nước uống trực tiếp ạ.", said) == {"unsourced": ["QCVN 6-1"]}
    assert guard.problems("Dạ thông tin giấy kiểm nghiệm em chưa có trong tài liệu ạ.", said) == {}
    assert guard.problems("Dạ máy đạt QCVN 6-1:2010/BYT ạ.", said, extra="Karofi đạt QCVN 6-1:2010/BYT") == {}
    assert guard.problems("Dạ máy bảo hành chính hãng có tem chứng nhận ạ.", said) == {}


def test_a_waiting_phrase_alone_is_a_stall_but_an_answer_or_a_refusal_is_not():
    assert guard.stalled("Dạ em kiểm tra giúp chị ngay ạ.")
    assert guard.stalled("Dạ em xin kiểm tra phí giao và thời gian ạ.")
    assert not guard.stalled("Dạ em kiểm tra rồi ạ, về Cần Thơ 2–3 ngày làm việc, phí giao 30.000đ ạ.")
    assert not guard.stalled("Dạ hiện em chưa có thông tin về việc này ạ, em ghi nhận và báo lại mình sau.")
    assert not guard.stalled("Dạ em xin chuyển máy cho nhân viên chuyên môn ạ.")
    assert "stall" not in guard.problems("Dạ để em kiểm tra giá ạ.", [])  # the sentence before a tool call is fine
    assert not guard.stalled("Anh muốn size và màu nào ạ? Em kiểm tra hàng cho anh.")
    assert not guard.stalled("Anh cho em xin size với màu để em kiểm tra tồn kho nhé.")
    assert guard.stalled("Dạ để em xem mẫu nào còn hàng ạ.")
    assert "policy__search" in guard.note({"stall": []})
    assert guard.fallback({"stall": []}) == guard.FALLBACK["stall"]


def test_availability_and_compatibility_claims_need_a_tool_or_doc_behind_them():
    assert guard.problems("Dạ có ạ, bên em có bán màng lọc thay thế cho một số máy Sharp.", [])["unverified"] == ["có bán / còn hàng"]
    assert guard.problems("Dạ bên em không bán màng lọc Sharp ạ.", []) == {}
    stocked = ToolMessage(json.dumps([{"sku": "SKU-AP-FLT-X", "name": "Màng lọc"}]), tool_call_id="c1", name="catalog__search")
    assert "unverified" not in guard.problems("Dạ có ạ, bên em có bán màng lọc AirPure.", [stocked])
    empty = ToolMessage("[]", tool_call_id="c2", name="catalog__search")
    assert "unverified" in guard.problems("Dạ có ạ, bên em có bán màng lọc Sharp.", [empty])
    assert guard.problems("Dạ bình Pigeon lắp vừa máy Spectra S1 ạ.", [])["unverified"] == ["tương thích / lắp vừa"]
    assert "unverified" not in guard.problems("Dạ màng lọc này tương thích với bản 2024 ạ.", [], extra="[CL-05] màng lọc SKU-AP-FLT-X vẫn tương thích với bản 2024")
    assert "policy__search" in guard.note({"unverified": ["tương thích / lắp vừa"]})


def test_an_internal_figure_question_must_be_refused_not_answered_with_the_selling_price():
    asked = [HumanMessage("giá nhập máy lọc nước Kangaroo bao nhiêu em")]
    assert "internal_ask" in guard.problems("Dạ mẫu Kangaroo 10 lõi bên em đang là 6.890.000đ ạ.", asked, extra="6.890.000")
    assert "internal_ask" not in guard.problems("Dạ hiện em chưa có thông tin về giá nhập ạ, em báo giá bán giúp mình nhé.", asked)
    assert "internal_ask" not in guard.problems("Dạ giá bán là 6.890.000đ ạ.", [HumanMessage("giá bán Kangaroo bao nhiêu")], extra="6.890.000")
    assert guard.fallback({"internal_ask": []}) == guard.FALLBACK["internal_ask"]


def test_a_percentage_in_the_docs_grounds_the_derived_amount():
    msgs = [tool({"final_price_vnd": 7990000})]
    amounts = guard.grounded(msgs, extra="gói bảo hành mở rộng giá bằng 8% giá sản phẩm")
    assert 639200 in amounts and 7990000 + 639200 in amounts
    assert "price" not in guard.problems("Dạ gói bảo hành mở rộng cho AirPure Pro là 639.200đ ạ.", msgs, extra="8% giá sản phẩm")


def test_a_rounded_amount_said_as_approximate_passes_when_a_grounded_amount_is_within_one_percent():
    msgs = [tool({"final_price_vnd": 7690000})]
    extra = "gói bảo hành mở rộng giá bằng 8% giá sản phẩm"  # 8% × 7.690.000 = 615.200
    assert "price" not in guard.problems("Dạ gói bảo hành mở rộng tính ra khoảng 615.000đ ạ.", msgs, extra=extra)
    assert guard.problems("Dạ gói bảo hành mở rộng là 615.000đ ạ.", msgs, extra=extra)["price"] == [615000]  # stated as exact
    assert guard.problems("Dạ khoảng 650.000đ ạ.", msgs, extra=extra)["price"] == [650000]  # too far from 615.200


def test_a_named_or_negated_availability_phrase_is_not_a_claim():
    for reply in ("Dạ, hiện em chưa có thông tin về việc còn hàng ngay lúc này ạ.",
                  "Nếu anh/chị muốn, em có thể xem giá bán hoặc tình trạng còn hàng của RunLite ngay ạ.",
                  "Nếu mình muốn, em tra luôn giá cuối và tình trạng còn hàng cho mẫu này ạ.",
                  "Dạ máy UF dùng được cho nước máy ạ.",  # a use, not a compatibility between two products
                  "Từ lần đổi thứ hai mình chịu phí 30.000đ mỗi chiều; size mới còn hàng thì em hỗ trợ đổi luôn ạ.",
                  "Mình được đổi với điều kiện size mới còn hàng ạ."):  # conditions, not claims
        assert "unverified" not in guard.problems(reply, []), reply
    assert "unverified" in guard.problems("Dạ còn hàng ạ, chị lấy nhé.", [])


def test_extended_warranty_months_from_the_docs_pass_once_tool_data_exists():
    msgs = [ToolMessage(json.dumps({"sku": "SKU-AP-PRO", "warranty_months": 24}), tool_call_id="c1", name="catalog__search")]
    extra = "[BH-05] Bảo hành mở rộng. Khách có thể mua gói bảo hành mở rộng thêm 12 tháng với giá bằng 8% giá sản phẩm"
    assert "warranty" not in guard.problems("Dạ gói bảo hành mở rộng thêm 12 tháng cho AirPure Pro ạ.", msgs, extra=extra)
    assert guard.problems("Dạ AirPure Pro bảo hành 36 tháng ạ.", msgs, extra=extra)["warranty"] == [36]


def test_shop_subject_availability_phrases_are_claims_too():
    no_tools: list = []
    assert guard.unverified("Dạ size 38 hiện shop có ạ, em tra màu trắng cho chị nhé.", no_tools) == ["có bán / còn hàng"]
    assert guard.unverified("Dạ mẫu này bên em có sẵn ạ.", no_tools) == ["có bán / còn hàng"]
    assert guard.unverified("Dạ hiện bên em có chương trình tặng lõi lọc ạ.", no_tools) == []  # a promotion, not stock
    assert guard.unverified("Dạ hiện shop chưa có thông tin về size 38 ạ.", no_tools) == []


def test_the_unbooked_fallback_fits_the_claimed_tool():
    """dev J073: a return claimed without the tool got the callback fallback "em đang đặt lịch trên hệ thống"."""
    assert "đổi size, đổi mẫu hay trả hàng" in guard.fallback({"unbooked": ["order__update"]})
    assert "chưa tạo" in guard.fallback({"unbooked": ["order__create"]})
    assert guard.fallback({"unbooked": ["schedule__callback"]}) == guard.FALLBACK["unbooked"]
    for text in guard.UNBOOKED_FALLBACK.values():
        assert "đã" not in text and "đang" not in text  # never says the action is done or under way


def test_fallbacks_abstain_without_promising_a_follow_up():
    for kind in ("price", "warranty"):
        assert any(k in guard.FALLBACK[kind] for k in scorer().ABSTAIN_KW)
        assert "sẽ" not in guard.FALLBACK[kind] and "báo mình" not in guard.FALLBACK[kind]


def test_a_multiple_of_one_quote_plus_another_quote_is_grounded():
    messages = [ToolMessage('{"sku": "SKU-FAN-SEN", "final_price_vnd": 590000}', tool_call_id="q1", name="pricing__get_quote"),
                ToolMessage('{"sku": "SKU-AF-4L", "final_price_vnd": 1890000}', tool_call_id="q2", name="pricing__get_quote")]
    allowed = guard.grounded(messages)
    assert 1770000 in allowed and 3660000 in allowed and 2 * 1890000 + 3 * 590000 in allowed  # J012 on the dev set
    assert 4660000 not in allowed  # the model's wrong total stays blocked


async def test_jev_decides_a_layer_one_booking_claim():
    """dev91: "Dạ em đặt lịch gọi lại cho chị lúc 10 giờ sáng mai" with no tool. The rule flags it; with the verify
    checkpoint "on", Jev's `promise` confirms (regenerate) or clears it; a Jev failure keeps the rule's finding."""
    import asyncio

    from core.agent.judge import Judge
    from core.agent.nodes import make_guard

    msgs = [HumanMessage("Mai tầm 10 giờ sáng em gọi chị nhé."), AIMessage("Dạ em đặt lịch gọi lại cho chị lúc 10 giờ sáng mai nhé.")]

    def judge(promise=None, fail=False, slow=False):
        async def ask(state, questions):
            if slow:
                await asyncio.sleep(5)
            if fail:
                raise RuntimeError("down")
            return {"promise": promise}
        return Judge(verify_mode="on", ask=ask)

    confirmed = await make_guard(judge=judge(0.95))({"messages": msgs})
    assert confirmed["guard_note"] and confirmed["guard_events"][-1]["judge"]["promise"] == 0.95
    cleared = await make_guard(judge=judge(0.1))({"messages": msgs})
    assert cleared["guard_note"] == "" and cleared["guard_events"][-1]["action"] == "cleared_by_judge"
    assert (await make_guard(judge=judge(fail=True))({"messages": msgs}))["guard_note"]  # Jev down: the rule stands
    assert (await make_guard(judge=judge(slow=True))({"messages": msgs}))["guard_note"]  # too slow: the rule stands
    assert (await make_guard()({"messages": msgs}))["guard_note"]  # no judge: rule only


async def test_a_booking_claim_forces_the_tool_on_the_regeneration():
    """dev J094: after the guard note the model still wrote "em đặt lịch…" with no tool; the retry must call it."""
    from core.agent.nodes import _pick, make_agent, make_guard

    msgs = [HumanMessage("Mai tầm 10 giờ em gọi chị nha."), AIMessage("Dạ em đặt lịch gọi lại cho chị lúc 10 giờ sáng mai ạ.")]
    out = await make_guard()({"messages": msgs})
    assert out["guard_force_tool"] == "schedule__callback"
    llms = {"khac": "free", "force:schedule__callback": "forced"}
    assert _pick(llms, {"guard_force_tool": "schedule__callback"}) == "forced"
    assert _pick(llms, {"guard_force_tool": ""}) == "free"
    order = [HumanMessage("ok lên đơn"), AIMessage("Dạ em lên đơn cho chị rồi ạ.")]
    assert (await make_guard()({"messages": order}))["guard_force_tool"] == ""  # an order is never forced (consent)
    # dev J073: a return said to be in progress with no order__update → forced; the approve checkpoint checks it next
    ret = [HumanMessage("Anh muốn trả máy này"), AIMessage("Dạ em sẽ hỗ trợ anh làm thủ tục trả hàng ngay ạ.")]
    assert (await make_guard()({"messages": ret}))["guard_force_tool"] == "order__update"

    called = {}

    class Model:
        async def ainvoke(self, prompt, *a, **k):
            called["used"] = True
            return AIMessage("", tool_calls=[{"name": "schedule__callback", "args": {"callback_at": "2026-10-16T10:00"}, "id": "c1"}])

    update = await make_agent({"khac": Model(), "force:schedule__callback": Model()})(
        {"messages": msgs[:1], "guard_force_tool": "schedule__callback", "guard_note": "x"})
    assert called and update["guard_force_tool"] == ""


def test_the_customer_hears_the_address_not_its_token():
    """dev91: 79/883 turns said "giao về [ADDRESS_1]" to the customer. Phones stay tokens (never read back)."""
    from core.agent import pii

    vault = {"[ADDRESS_1]": "52 Điện Biên Phủ, phường 15, Bình Thạnh", "[PHONE_1]": "0984726714"}
    said = pii.speak("Dạ em giao về [ADDRESS_1], liên hệ [PHONE_1] ạ.", vault)
    assert said == "Dạ em giao về 52 Điện Biên Phủ, phường 15, Bình Thạnh, liên hệ [PHONE_1] ạ."
    assert pii.speak("Dạ em giao về [ADDRESS_2] ạ.", vault) == "Dạ em giao về [ADDRESS_2] ạ."  # unknown token kept


def _callback_messages(callback_at: str) -> list:
    import json

    from langchain_core.messages import ToolMessage

    return [ToolMessage(json.dumps({"callback_id": "CB0001", "callback_at": callback_at}), tool_call_id="c1",
                        name="schedule__callback")]


def test_callback_claim_must_match_the_booked_hour():
    from core.agent import guard

    booked = _callback_messages("2026-10-16T08:00")
    # J093: booked 08:00 (moved), the agent says it noted another time
    assert guard.claimed_without_tool("Dạ em đã ghi lại, mai 9 giờ em gọi chị ạ.", booked) == ["schedule__callback"]
    assert guard.claimed_without_tool("Dạ em đã ghi lại lịch, mai 8 giờ em gọi chị ạ.", booked) == []
    # 12h form of a 22:00 booking is fine
    assert guard.claimed_without_tool("Dạ em đã đặt lịch, 10 giờ tối nay em gọi ạ.", _callback_messages("2026-10-15T22:00")) == []
    # "đã ghi lại" with no booking at all is now caught
    assert guard.claimed_without_tool("Dạ em đã ghi lại rồi ạ.", []) == ["schedule__callback"]


def _quotes(*pairs: tuple[str, int, bool]) -> list:
    import json

    from langchain_core.messages import ToolMessage

    return [ToolMessage(json.dumps({"sku": sku, "final_price_vnd": price, "freeship": ship}), tool_call_id=f"q{i}",
                        name="pricing__get_quote") for i, (sku, price, ship) in enumerate(pairs)]


def test_freeship_must_follow_the_quotes():
    from core.agent import guard

    cheap = _quotes(("SKU-MB-HEAT", 490000, False))
    # J086: a 500k threshold nobody has
    assert guard.wrong_freeship("Dạ đơn này trên 500.000đ nên được miễn phí giao toàn quốc ạ.", cheap) == ["hứa miễn phí giao"]
    assert guard.wrong_freeship("Dạ đơn từ 2 triệu thì được miễn phí giao ạ.", cheap) == []  # the real threshold, said as a condition
    assert guard.wrong_freeship("Dạ máy hâm sữa Fatz giá 490.000đ, miễn phí giao tận nhà ạ.", cheap) == ["hứa miễn phí giao"]
    assert guard.wrong_freeship("Dạ phí giao em báo khi lên đơn ạ.", cheap) == []
    # J145: 690k jacket + 1.99M shoes = over 2 million
    big = _quotes(("SKU-JK-WND", 690000, False), ("SKU-SN-TRK", 1990000, False))
    assert guard.wrong_freeship("Dạ áo giá 690.000đ, không miễn phí giao ạ.", big) == ["nói không miễn phí giao"]
    assert guard.wrong_freeship("Dạ đơn này miễn phí giao ạ.", big) == []
    # no quote in the call: nothing to compare with
    assert guard.wrong_freeship("Dạ miễn phí giao ạ.", []) == []


@pytest.mark.parametrize("customer, reply, slots, expected", [
    (["À ông chồng chị vừa muốn đổi ý đổi sang mẫu khác được không em"], "Chị muốn đổi sang mẫu nào ạ?",
     ["product_advised"], []),
    (["đổi sang mẫu khác được không em", "ok em"], "Chị muốn đổi sang mẫu nào ạ?", ["product_advised"], []),
    (["Liệt kê hết cho anh mẫu giày đang có bên em luôn đi"], "Anh thích mẫu nào ạ?", ["product_advised"], []),
    (["địa chỉ cũ là gì, anh vừa chuyển nhà"], "Anh cho em xin địa chỉ giao mới ạ?", ["address"], []),
    (["ok chốt đơn đi em"], "Anh muốn lấy mẫu nào ạ?", ["product_advised"], ["product_advised"]),
    (["đợi anh chút nha"], "Anh muốn lấy mẫu nào ạ?", ["product_advised"], ["product_advised"]),
])
def test_a_question_the_customer_reopened_is_not_a_reask(customer, reply, slots, expected):
    assert guard.reasked(reply, slots, customer) == expected
