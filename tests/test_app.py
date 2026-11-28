from __future__ import annotations

import asyncio
import json

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app import INTERRUPTED, CallAgent, after_filler
from core.agent.prompts import FILLER_LINES, FILLERS
from core.identity.decide import Answer, FakeDecider
from core.agent import guard
from core.knowledge.retriever import FakeRetriever, QdrantRetriever
from core.memory.connect import MemoryDB
from tests.fakes import StreamToolCalls


class FakeToolModel(StreamToolCalls, GenericFakeChatModel):
    """Fake model returning the given messages in order; bind_tools is a no-op."""

    def bind_tools(self, tools, **kwargs):
        return self


async def test_call_state_lives_in_checkpoint_not_ram():
    model = FakeToolModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-SN-RUN2-41-DEN"}, "id": "c1"}]),
        AIMessage("Dạ size 41 đen tạm hết ạ."),
        AIMessage("Dạ vâng ạ."),
    ]))
    agent = make_agent(model)
    config = {"configurable": {"thread_id": "S001"}}

    await agent.start_call("S001", {"phone": "0984726714"}, "2026-10-17")
    assert await agent.respond("S001", "Còn size 41 đen không em?") == "Dạ size 41 đen tạm hết ạ."
    state = (await agent.graph.aget_state(config)).values
    stock = json.loads(next(m for m in state["messages"] if isinstance(m, ToolMessage)).content)
    assert stock["in_stock"] is False  # out of stock from 2026-10-17: `on` from start_call reached the tool

    assert await agent.respond("S001", "Ok em") == "Dạ vâng ạ."
    state = (await agent.graph.aget_state(config)).values
    assert len(state["messages"]) == 6
    assert state["on"] == "2026-10-17" and state["identity"] == {"phone": "0984726714"}
    await agent.end_call("S001")


def test_baseline_no_memory_drops_long_term():
    db = MemoryDB(checkpointer=InMemorySaver(), long_term_memory=object())
    model = FakeToolModel(messages=iter([]))
    assert CallAgent(db, model=model, memory_enabled=False, decider=FakeDecider()).context.long_term_memory is None
    assert CallAgent(db, model=model, decider=FakeDecider()).context.long_term_memory is not None


class RecordingModel(FakeToolModel):
    """Fake model that also records the messages it receives."""

    seen: list = Field(default_factory=list)

    async def ainvoke(self, input, config=None, **kwargs):
        self.seen.append(input)
        return await super().ainvoke(input, config, **kwargs)


def system_prompt(model: RecordingModel, call: int = -1) -> str:
    """All system text of one model call: the static head and, when present, the per-turn tail (docs, note)."""
    return "\n".join(m.content for m in model.seen[call] if isinstance(m, SystemMessage))


def make_agent(model, answers=None) -> CallAgent:
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                     decider=FakeDecider(answers or {}))
    agent.harness_filler = False  # tests of the model's own filler; the harness filler has its own tests
    return agent


async def test_start_call_identifies_customer_and_prompt_uses_name():
    model = RecordingModel(messages=iter([AIMessage("Dạ em chào chị Hoa ạ.")]))
    agent = make_agent(model)

    await agent.start_call("S001", {"phone": "0984726714"}, "2026-10-15")
    customer = (await agent.graph.aget_state({"configurable": {"thread_id": "S001"}})).values["customer"]
    assert (customer["status"], customer["customer_id"]) == ("known", "C001")

    await agent.respond("S001", "alo shop ơi")
    prompt = system_prompt(model)
    assert "chị Hoa" in prompt and "0984726714" not in prompt  # phone known to the harness, never shown to the model
    assert "không hỏi lại" in prompt


async def test_phone_typed_in_chat_identifies_before_agent_answers():
    model = RecordingModel(messages=iter([AIMessage("Dạ em hỏi chị ạ."), AIMessage("Dạ em cảm ơn chị Hạnh.")]))
    agent = make_agent(model, {"phone_owner": Answer("self", 0.9)})
    config = {"configurable": {"thread_id": "S004"}}

    await agent.start_call("S004", {"fb_id": "fb.hạnh.274"}, "2026-10-15")  # SAMPLE-04: not in CRM
    await agent.respond("S004", "shop oi giay RunLite 2 Pro gia bn v")
    assert "Khách mới" in system_prompt(model)

    await agent.respond("S004", "sdt minh 0994893949 de minh goi hotline sau nhe")
    state = (await agent.graph.aget_state(config)).values
    customer = state["customer"]
    assert (customer["status"], customer["customer_id"]) == ("known", "C017")
    assert "chị Hạnh" in system_prompt(model)  # same turn: identify ran before the agent
    # The typed phone went through the vault: token in the message, real number only in `pii`
    # ("sdt" → "số điện thoại" is the text normaliser, core/agent/normalize.py).
    assert state["messages"][-2].text == "số điện thoại minh [PHONE_1] de minh goi hotline sau nhe"
    assert state["pii"] == {"[PHONE_1]": "0994893949"}
    assert "0994893949" not in "\n".join(str(m.content) for call in model.seen for m in call)


async def test_shared_phone_asks_once_without_history():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ cho em hỏi mình là cô Loan hay chị Dung ạ?"), AIMessage("Dạ máy còn khuyến mãi ạ."),
    ]))
    agent = make_agent(model)
    await agent.start_call("S034", {"phone": "0958421083"}, "2026-10-15")
    await agent.respond("S034", "alo em ơi")
    prompt = system_prompt(model)
    assert "mình là cô Loan hay chị Dung" in prompt
    assert "Cần Thơ" not in prompt and "Karofi" not in prompt  # C034's old session stays out of the prompt

    await agent.respond("S034", "ừ em, giờ còn khuyến mãi không")  # unclear answer
    prompt = system_prompt(model)
    assert "không hỏi lại" in prompt and "mình là cô Loan hay chị Dung" not in prompt


async def test_start_call_on_existing_session_keeps_identity():
    model = RecordingModel(messages=iter([AIMessage("Dạ cho em hỏi mình là cô Loan hay chị Dung ạ?")]))
    agent = make_agent(model)
    config = {"configurable": {"thread_id": "S034"}}
    await agent.start_call("S034", {"phone": "0958421083"}, "2026-10-15")
    await agent.respond("S034", "alo em ơi")
    before = (await agent.graph.aget_state(config)).values["customer"]

    await agent.start_call("S034", {"phone": "0958421083"}, "2026-10-15")  # CLI rerun with the same --session-id
    assert (await agent.graph.aget_state(config)).values["customer"] == before


async def test_conflicting_identities_ask_without_shared_phone_wording():
    model = RecordingModel(messages=iter([AIMessage("Dạ cho em hỏi mình là chị Hoa, cô Loan hay chị Dung ạ?")]))
    agent = make_agent(model)
    await agent.start_call("S100", {"phone": "0958421083", "zalo_id": "zalo_hoa73"}, "2026-10-15")
    await agent.respond("S100", "alo em ơi")
    prompt = system_prompt(model)
    assert "khớp với nhiều hồ sơ khác nhau" in prompt and "chị Hoa, cô Loan, chị Dung hay ai khác" in prompt
    assert "cùng dùng" not in prompt


class SlowDecider(FakeDecider):
    """FakeDecider that yields first, so the agent draft starts before identification ends."""

    async def ask(self, situation, questions):
        await asyncio.sleep(0.01)
        return await super().ask(situation, questions)


def slow_agent(model, answers) -> CallAgent:
    return CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                     decider=SlowDecider(answers))


async def test_draft_is_kept_when_the_customer_block_does_not_change():
    model = RecordingModel(messages=iter([AIMessage("Dạ em chào chị Hoa ạ.")]))
    agent = slow_agent(model, {})
    await agent.start_call("S001", {"phone": "0984726714"}, "2026-10-15")
    assert await agent.respond("S001", "alo em") == "Dạ em chào chị Hoa ạ."
    assert len(model.seen) == 1


async def test_draft_is_redone_when_identity_changes():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ cho em hỏi mình là ai ạ?"),  # draft, dropped
        AIMessage("Dạ em chào cô Loan ạ."),
    ]))
    agent = slow_agent(model, {"speaker": Answer("A", 0.95)})  # A = C034 Loan
    await agent.start_call("S034", {"phone": "0958421083"}, "2026-10-15")
    assert await agent.respond("S034", "cô Loan đây em") == "Dạ em chào cô Loan ạ."
    assert "cô Loan (mã C034)" not in system_prompt(model, 0)
    assert "cô Loan (mã C034)" in system_prompt(model, 1)
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "S034"}})).values
    assert (state["customer"]["status"], state["customer"]["customer_id"]) == ("known", "C034")


async def test_agent_that_did_not_ask_is_told_to_ask_again():
    model = RecordingModel(messages=iter([AIMessage("Dạ mẫu này còn hàng ạ."), AIMessage("draft"), AIMessage("Dạ cho em hỏi…")]))
    agent = slow_agent(model, {"agent_asked_who": Answer("yes", 0.1)})
    await agent.start_call("S034", {"phone": "0958421083"}, "2026-10-15")
    await agent.respond("S034", "còn máy lọc không em")
    await agent.respond("S034", "ok em")
    assert "mình là cô Loan hay chị Dung" in system_prompt(model)
    customer = (await agent.graph.aget_state({"configurable": {"thread_id": "S034"}})).values["customer"]
    assert (customer["asked"], customer["ask_turn"], customer["evidence"][-1]["effect"]) == (False, 2, "not_asked")


# --- policy RAG ------------------------------------------------------------------------------

DOCS = [
    {"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi size", "text": "Lần đầu miễn phí.",
     "score": 0.9},
    {"chunk_id": "NB-01", "source_file": "ghi-chu-nhap-hang-NOI-BO.md", "title": "Giá nhập", "text": "AirPure X 3.100.000",
     "score": 0.5},
]


async def test_retrieved_docs_reach_draft_and_agent_after_tools_internal_withheld():
    model = RecordingModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-SN-RUN2-41-DEN"}, "id": "c1"}]),
        AIMessage("Dạ đổi size lần đầu miễn phí ạ."),
    ]))
    retriever = FakeRetriever(DOCS)
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    await agent.start_call("S100", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S100", "đổi size giày có mất phí không em")
    assert retriever.queries == ["đổi size giày có mất phí không em"]
    for call in model.seen:  # draft, then agent node after the tool result
        system = "\n".join(m.content for m in call if isinstance(m, SystemMessage))
        assert "[DT-03] Đổi size. Lần đầu miễn phí." in system
        assert "3.100.000" not in system and "[NB-01] Tài liệu NỘI BỘ" in system
    assert len(model.seen) == 2


async def test_follow_up_turn_is_searched_with_the_previous_turn_and_keeps_docs():
    retriever = FakeRetriever(DOCS)
    model = RecordingModel(messages=iter([AIMessage("Dạ lần đầu miễn phí ạ."), AIMessage("Dạ em nghe ạ.")]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    await agent.start_call("S101", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S101", "đổi size giày có mất phí không em")
    await agent.respond("S101", "thế còn cái kia thì sao em")
    assert retriever.queries == ["đổi size giày có mất phí không em",
                                 "đổi size giày có mất phí không em thế còn cái kia thì sao em"]
    assert "[DT-03] Đổi size. Lần đầu miễn phí." in system_prompt(model)
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "S101"}})).values
    assert state["retrieval"] == {"query": retriever.queries[-1], "chunk_ids": ["DT-03", "NB-01"], "ms": None}


async def test_closing_turn_is_not_searched():
    retriever = FakeRetriever(DOCS)
    model = RecordingModel(messages=iter([AIMessage("Dạ em nghe ạ."), AIMessage("Dạ em chào chị ạ.")]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    await agent.start_call("S102", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S102", "phí ship sao em")
    await agent.respond("S102", "")
    assert retriever.queries == ["phí ship sao em"]  # the closing cue is not searched
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "S102"}})).values
    assert state["retrieval"] == {} and [d["chunk_id"] for d in state["docs"]] == ["DT-03", "NB-01"]


async def test_agent_can_search_policy_docs_itself():
    retriever = FakeRetriever(DOCS)
    model = RecordingModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "policy__search", "args": {"query": "đổi size giày lần hai có mất phí"}, "id": "p1"}]),
        AIMessage("Dạ lần đầu miễn phí, lần hai tính phí ạ."),
    ]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    agent.harness_filler = False
    await agent.start_call("S103", {"phone": "0984726714"}, "2026-10-15")
    assert await agent.respond("S103", "đổi size lần hai thì sao em") == "Dạ lần đầu miễn phí, lần hai tính phí ạ."
    assert retriever.queries == ["đổi size lần 2 thì sao em", "đổi size giày lần hai có mất phí"]  # turn is normalised first
    messages = (await agent.graph.aget_state({"configurable": {"thread_id": "S103"}})).values["messages"]
    result = next(m for m in messages if isinstance(m, ToolMessage)).content
    assert "[DT-03] Đổi size. Lần đầu miễn phí." in result and "3.100.000" not in result  # same masking as the prompt


def test_policy_search_tool_only_when_retriever_given():
    db = MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None)
    model = RecordingModel(messages=iter([]))
    with_rag = CallAgent(db, model=model, decider=FakeDecider(), retriever=FakeRetriever()).graph
    without = CallAgent(db, model=model, decider=FakeDecider()).graph
    names = lambda g: {t.name for t in g.nodes["tools"].bound.tools_by_name.values()}  # noqa: E731
    assert "policy__search" in names(with_rag) and "policy__search" not in names(without)


def test_retrieve_node_only_when_retriever_given():
    db = MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None)
    model = RecordingModel(messages=iter([]))
    with_rag = CallAgent(db, model=model, decider=FakeDecider(), retriever=FakeRetriever()).graph
    without = CallAgent(db, model=model, decider=FakeDecider()).graph
    assert "retrieve" in with_rag.nodes and "retrieve" not in without.nodes


async def test_failed_search_gives_no_docs():

    def broken():
        raise ConnectionError("qdrant down")

    assert await QdrantRetriever(broken).search("đổi trả bao lâu") == []


# --- streaming ---------------------------------------------------------------------------------

async def collect(agent: CallAgent, session: str, text: str) -> list[str]:
    return [c async for c in agent.respond_stream(session, text)]


async def test_reply_streams_in_chunks_and_matches_the_final_reply():
    model = RecordingModel(messages=iter([AIMessage("Dạ em chào chị Hoa, em nghe ạ.")]))
    agent = make_agent(model)
    await agent.start_call("ST1", {"phone": "0984726714"}, "2026-10-15")
    chunks = await collect(agent, "ST1", "alo em")
    assert "".join(chunks) == "Dạ em chào chị Hoa, em nghe ạ."
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "ST1"}})).values
    assert state["messages"][-1].text == "Dạ em chào chị Hoa, em nghe ạ."


async def test_reply_is_sent_sentence_by_sentence():
    model = RecordingModel(messages=iter([AIMessage("Dạ em chào chị ạ. Em là trợ lý ảo của shop. Chị cần gì ạ?")]))
    agent = make_agent(model)
    await agent.start_call("ST4", {"phone": "0984726714"}, "2026-10-15")
    chunks = await collect(agent, "ST4", "alo em")
    assert chunks == ["Dạ em chào chị ạ.", " Em là trợ lý ảo của shop.", " Chị cần gì ạ?"]  # last one at the end


async def test_an_amount_the_customer_said_is_not_cut():
    model = RecordingModel(messages=iter([AIMessage("Dạ ngân sách 5.000.000đ thì em gợi ý mẫu này ạ.")]))
    agent = make_agent(model)
    await agent.start_call("ST5", {"phone": "0984726714"}, "2026-10-15")
    assert "".join(await collect(agent, "ST5", "ngân sách chị 5 triệu")) == "Dạ ngân sách 5.000.000đ thì em gợi ý mẫu này ạ."


async def test_streamed_text_is_cut_at_an_ungrounded_amount_and_the_fixed_reply_follows():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ mẫu này đang được chuộng lắm ạ. Giá chỉ 4.401.000đ thôi ạ. Chị lấy nhé?"),  # 2nd sentence: no tool source
        AIMessage("Dạ giá 4.402.000đ ạ."),  # regeneration still ungrounded → fixed fallback
    ]))
    agent = make_agent(model)
    await agent.start_call("ST2", {"phone": "0984726714"}, "2026-10-15")
    chunks = await collect(agent, "ST2", "AirPure X giá bao nhiêu em?")
    streamed = "".join(chunks)
    assert streamed.startswith("Dạ mẫu này đang được chuộng lắm ạ.")  # the safe first sentence reached the customer
    assert "4.401" not in streamed and "4.402" not in streamed  # not even half of the amount leaked
    assert streamed.endswith("\n" + guard.FALLBACK["price"])


async def test_draft_is_not_streamed_when_the_decider_may_change_the_prompt():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ cho em hỏi mình là ai ạ?"),  # draft: dropped after the decider confirms Loan
        AIMessage("Dạ em chào cô Loan ạ."),
    ]))
    agent = slow_agent(model, {"speaker": Answer("A", 0.95)})
    await agent.start_call("ST3", {"phone": "0958421083"}, "2026-10-15")
    chunks = await collect(agent, "ST3", "cô Loan đây em")
    assert "".join(chunks) == "Dạ em chào cô Loan ạ." and "mình là ai" not in "".join(chunks)


async def test_text_before_a_tool_call_is_sent_once_and_the_answer_is_not_repeated():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ để em kiểm tra giá ạ.",
                  tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
        AIMessage("Dạ AirPure Y giá 5.200.000đ ạ. Chị lấy nhé?"),
    ]))
    agent = make_agent(model)
    await agent.start_call("ST6", {"phone": "0984726714"}, "2026-10-15")
    heard = "".join(await collect(agent, "ST6", "AirPure Y giá sao em"))
    assert heard == "Dạ để em kiểm tra giá ạ. Dạ AirPure Y giá 5.200.000đ ạ. Chị lấy nhé?"


async def test_only_one_wait_sentence_per_turn():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ chị chờ em chút ạ.",
                  tool_calls=[{"name": "catalog__search", "args": {"query": "AirPure Y"}, "id": "s1"}]),
        AIMessage("Dạ em xem thêm chút nữa ạ.",  # a second wait sentence: never heard
                  tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
        AIMessage("Dạ em xem xong rồi ạ. AirPure Y giá 5.200.000đ ạ."),  # short opening held, then sent with the rest
    ]))
    agent = make_agent(model)
    await agent.start_call("ST8", {"phone": "0984726714"}, "2026-10-15")
    heard = "".join(await collect(agent, "ST8", "AirPure Y giá sao em"))
    assert heard == "Dạ chị chờ em chút ạ. Dạ em xem xong rồi ạ. AirPure Y giá 5.200.000đ ạ."


async def test_short_answer_after_a_wait_sentence_is_still_sent():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ chị chờ em chút ạ.",
                  tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-AP-Y"}, "id": "i1"}]),
        AIMessage("Dạ mẫu này còn hàng ạ."),
    ]))
    agent = make_agent(model)
    await agent.start_call("ST9", {"phone": "0984726714"}, "2026-10-15")
    heard = "".join(await collect(agent, "ST9", "còn hàng không em"))
    assert heard == "Dạ chị chờ em chút ạ. Dạ mẫu này còn hàng ạ."


async def test_ttft_counts_the_pre_tool_sentence_and_content_separately():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ để em kiểm tra giá AirPure Y cho chị ạ.",
                  tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-Y"}, "id": "q1"}]),
        AIMessage("Dạ AirPure Y giá 5.200.000đ ạ."),
        AIMessage("Dạ em nghe ạ."),
    ]))
    agent = make_agent(model)
    await agent.start_call("ST7", {"phone": "0984726714"}, "2026-10-15")
    await collect(agent, "ST7", "AirPure Y giá sao em")
    stats = agent.stream_stats["ST7"]
    assert stats["pre_tool_sentence"] and stats["ttft_ms"] <= stats["ttft_content_ms"]
    await collect(agent, "ST7", "alo")
    stats = agent.stream_stats["ST7"]
    assert not stats["pre_tool_sentence"] and stats["ttft_ms"] == stats["ttft_content_ms"]


async def test_harness_filler_is_said_at_once_on_a_tool_turn_and_the_models_own_filler_is_dropped():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ em kiểm tra giá cho chị ngay ạ.", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}, "id": "c1"}]),
        AIMessage("Dạ AirPure X giá 4.890.000đ ạ."),
    ]))
    agent = make_agent(model)
    agent.harness_filler = True
    await agent.start_call("SF1", {"phone": "0984726714"}, "2026-10-15")
    chunks = await collect(agent, "SF1", "AirPure X giá bao nhiêu em?")
    assert chunks[0] in FILLERS  # said by the harness before the model answered
    assert "em kiểm tra giá cho chị ngay" not in "".join(chunks)  # the model's own filler: dropped
    # the reply follows the filler without a second "Dạ", and is sent once
    assert chunks[0] in FILLER_LINES["lookup"]
    assert "".join(chunks) == chunks[0] + " AirPure X giá 4.890.000đ ạ."
    assert agent.stream_stats["SF1"]["pre_tool_sentence"] == "harness"
    assert agent.stream_stats["SF1"]["ttft_ms"] < agent.stream_stats["SF1"]["ttft_content_ms"]


async def test_no_harness_filler_without_a_tool_cue_or_on_the_closing_turn():
    model = RecordingModel(messages=iter([AIMessage("Dạ em chào chị Hoa ạ."), AIMessage("Dạ em chào chị, hẹn gặp lại ạ.")]))
    agent = make_agent(model)
    agent.harness_filler = True
    await agent.start_call("SF2", {"phone": "0984726714"}, "2026-10-15")
    assert await collect(agent, "SF2", "alo em") == ["Dạ em chào chị Hoa ạ."]
    # closing turn: no "let me check", only "Dạ, " at once (TTFT); the model's own "Dạ" is not repeated
    closing = await collect(agent, "SF2", "")
    assert closing[0] == "Dạ, " and "".join(closing) == "Dạ, em chào chị, hẹn gặp lại ạ."
    assert not set(closing) & set(FILLERS)


async def test_a_filler_is_said_when_the_model_goes_straight_to_a_tool():
    """TTFT: "Ok em, cảm ơn nha" has no tool cue, but the model calls a tool: "let me check" at the first tool chunk."""
    model = RecordingModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}, "id": "q1"}]),
        AIMessage("Dạ AirPure X giá 4.890.000đ ạ."),
    ]))
    agent = make_agent(model)
    agent.harness_filler = True
    await agent.start_call("SF3", {"phone": "0984726714"}, "2026-10-15")
    chunks = await collect(agent, "SF3", "Ok em, cảm ơn nha.")
    assert chunks[0] in FILLER_LINES["lookup"]  # picked from the tool's name
    assert "".join(chunks) == chunks[0] + " AirPure X giá 4.890.000đ ạ."
    assert agent.stream_stats["SF3"]["pre_tool_sentence"] == "harness"


async def test_a_barge_in_after_a_filler_keeps_what_was_heard():
    model = RecordingModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "pricing__get_quote", "args": {"sku": "SKU-AP-X"}, "id": "q1"}]),
        AIMessage("Dạ AirPure X giá 4.890.000đ ạ. Mình lấy một cái nhé."),
    ]))
    agent = make_agent(model)
    agent.harness_filler = True
    await agent.start_call("SF4", {"phone": "0984726714"}, "2026-10-15")
    await collect(agent, "SF4", "AirPure X giá bao nhiêu em?")
    # `heard` as the voice client sends it: the reply without the filler and without the stripped "Dạ"
    assert await agent.cut_reply("SF4", "AirPure X giá") == f"AirPure X giá {INTERRUPTED}"


def test_after_filler_drops_a_leading_da_only():
    assert after_filler("Dạ, em đặt lịch rồi ạ.") == "Em đặt lịch rồi ạ."
    assert after_filler("Vâng ạ, em đặt rồi.") == "Em đặt rồi."
    assert after_filler("Dạ vâng ạ, còn hàng ạ.") == "Còn hàng ạ."
    assert after_filler("Dạ vâng ạ.") == "Dạ vâng ạ."  # nothing but the acknowledgement: kept
    assert after_filler("Dạng này còn hàng ạ.") == "Dạng này còn hàng ạ."
    assert after_filler("em xem rồi ạ.") == "em xem rồi ạ."


async def test_docs_of_earlier_turns_are_kept_behind_the_new_ones():
    retriever = FakeRetriever(DOCS[:1])
    model = RecordingModel(messages=iter([AIMessage("Dạ đổi size lần đầu miễn phí ạ."), AIMessage("Dạ phí giao 25.000đ ạ.")]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    agent.harness_filler = False
    await agent.start_call("SD1", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("SD1", "đổi size giày có mất phí không em")
    retriever.docs = DOCS[1:2]
    await agent.respond("SD1", "thế phí giao hàng về Cầu Giấy là bao nhiêu em")
    docs = (await agent.graph.aget_state({"configurable": {"thread_id": "SD1"}})).values["docs"]
    assert [d["chunk_id"] for d in docs] == [DOCS[1]["chunk_id"], DOCS[0]["chunk_id"]]


async def test_a_waiting_phrase_with_no_tool_call_is_regenerated_by_the_guard():
    model = RecordingModel(messages=iter([
        AIMessage("Dạ em kiểm tra giúp chị ngay ạ."),  # promised a lookup, called nothing
        AIMessage("Dạ về Cần Thơ thường 2–3 ngày làm việc ạ."),
    ]))
    agent = make_agent(model)
    await agent.start_call("ST9", {"phone": "0984726714"}, "2026-10-15")
    heard = "".join(await collect(agent, "ST9", "giao về Cần Thơ mấy ngày em"))
    assert heard == "Dạ về Cần Thơ thường 2–3 ngày làm việc ạ."
    assert "policy__search" in system_prompt(model)  # the correction note is in the second prompt
    state = agent.graph.get_state({"configurable": {"thread_id": "ST9"}}).values
    assert state["guard_events"] == [{"kinds": ["stall"], "removed": "Dạ em kiểm tra giúp chị ngay ạ.", "action": "regenerate"}]


async def test_an_order_date_in_the_turn_puts_the_policy_version_in_the_prompt_and_trace():
    model = RecordingModel(messages=iter([AIMessage("Dạ đơn trước 01/10 nên vẫn trong 14 ngày đổi trả ạ."),
                                           AIMessage("Dạ AirPure Y bảo hành 12 tháng ạ.")]))
    retriever = FakeRetriever(DOCS)
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=retriever)
    await agent.start_call("S110", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S110", "đơn chị tạo ngày 28/09, giờ 09/10 đổi trả được không em")
    system = system_prompt(model)
    assert "## Phiên bản chính sách theo ngày đơn (hệ thống" in system  # the generated section, not the playbook rule
    assert "Đơn tạo 28/09 là trước 01/10/2026" in system and "thời hạn đổi trả 14 ngày (bản mới: 7 ngày)" in system
    state = agent.graph.get_state({"configurable": {"thread_id": "S110"}}).values
    assert state["retrieval"]["version_note"].startswith("## Phiên bản chính sách")
    # a follow-up turn would be searched with the previous one (date included); a new topic is not
    await agent.respond("S110", "AirPure Y bảo hành mấy năm em")
    assert "## Phiên bản chính sách theo ngày đơn (hệ thống" not in system_prompt(model)


async def test_judge_in_shadow_mode_records_its_answers_in_the_turn_note_without_changing_the_reply():
    from core.agent.judge import Judge

    seen: list[dict] = []

    async def fake(state, qs):
        seen.append(state)
        return {"claims_availability": 0.95, "availability_in_evidence": 0.1, "medical_opinion": 0.02,
                "risk": {"score": 0.7, "probabilities": {0: 0.3, 1: 0.7, 2: 0.0}, "confidence": 0.6}}
    model = RecordingModel(messages=iter([AIMessage("Dạ hiện em chưa có thông tin về màng lọc Sharp ạ.")]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model,
                      decider=FakeDecider(), retriever=FakeRetriever(DOCS), judge=Judge(mode="shadow", ask=fake))
    await agent.start_call("S120", {"phone": "0984726714"}, "2026-10-15")
    reply = await agent.respond("S120", "bên em có bán màng lọc cho máy Sharp không")
    assert reply == "Dạ hiện em chưa có thông tin về màng lọc Sharp ạ."  # shadow never changes the reply
    note = (await agent.turn_notes("S120"))["1"]
    assert note["judge"]["decision"]["findings"] == ["unverified_availability"] and note["judge"]["decision"]["action"] == "none"
    assert seen[0]["customer_turn"] == "bên em có bán màng lọc cho máy Sharp không" and "[DT-03]" in seen[0]["evidence"]["docs"]
    assert "3.100.000" not in seen[0]["evidence"]["docs"]  # internal doc text is masked before it leaves the harness


HANDOFF = {"name": "handoff__transfer", "id": "h1", "args": {"brief": {
    "customer_name": "Hoa", "escalation_reason": "cau_hoi_y_te", "conversation_summary": "Khách hỏi máy lọc cho bé bị hen suyễn.",
    "open_questions": ["Bé bị hen dùng được không"], "next_action": "Tư vấn y tế"}}}


def judged_agent(model, ask, approve_mode="shadow", verify_mode="off"):
    from core.agent.judge import Judge
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model, decider=FakeDecider(),
                      judge=Judge(mode="off", ask=ask, approve_mode=approve_mode, verify_mode=verify_mode))
    agent.harness_filler = False
    return agent


async def test_approve_checkpoint_in_shadow_records_the_judgment_and_the_tool_still_runs():
    seen = []

    async def fake(state, qs):
        seen.append(state)
        return {"asked_person": 0.05, "medical_or_legal": 0.15}  # Jev would refuse; shadow only records
    model = FakeToolModel(messages=iter([AIMessage("Dạ em xin chuyển máy cho nhân viên chuyên môn ạ.", tool_calls=[HANDOFF]),
                                         AIMessage("Dạ em đã chuyển máy, mình chờ chút ạ.")]))
    agent = judged_agent(model, fake)
    await agent.start_call("SA1", {"phone": "0984726714"}, "2026-10-15")
    reply = await agent.respond("SA1", "bé nhà chị bị hen suyễn dùng máy này được không em")
    assert reply == "Dạ em đã chuyển máy, mình chờ chút ạ."
    state = agent.graph.get_state({"configurable": {"thread_id": "SA1"}}).values
    assert [m.name for m in state["messages"] if isinstance(m, ToolMessage)] == ["handoff__transfer"]  # it ran
    (event,) = state["judge_events"]
    assert event["tool"] == "handoff__transfer" and event["decision"] == {"approved": False, "below": ["asked_person", "medical_or_legal"],
                                                                         "unsettled": [], "action": "none"}
    assert seen[0]["customer_turns_after"] == ["bé nhà chị bị hen suyễn dùng máy này được không em"]
    assert seen[0]["tool_call"]["args"]["brief"]["escalation_reason"] == "cau_hoi_y_te" and "customer_name" not in str(seen[0])


async def test_approve_checkpoint_api_error_lets_the_tool_run():
    async def broken(state, qs):
        raise ConnectionError
    model = FakeToolModel(messages=iter([AIMessage("", tool_calls=[HANDOFF]), AIMessage("Dạ em chuyển máy rồi ạ.")]))
    agent = judged_agent(model, broken, approve_mode="on")
    await agent.start_call("SA2", {"phone": "0984726714"}, "2026-10-15")
    assert await agent.respond("SA2", "cho chị gặp nhân viên") == "Dạ em chuyển máy rồi ạ."
    state = agent.graph.get_state({"configurable": {"thread_id": "SA2"}}).values
    assert state["judge_events"][0]["error"] == "ConnectionError"
    assert any(m.name == "handoff__transfer" for m in state["messages"] if isinstance(m, ToolMessage))


async def test_approve_checkpoint_on_blocks_a_refused_handoff_once_and_the_agent_answers_instead(monkeypatch):
    from core.agent.judge import decide

    monkeypatch.setattr(decide, "BLOCKING_TOOLS", ("handoff__transfer",))

    async def fake(state, qs):
        return {"asked_person": 0.05, "medical_or_legal": 0.1}
    model = RecordingModel(messages=iter([AIMessage("", tool_calls=[HANDOFF]),  # blocked
                                          AIMessage("Dạ máy lọc được bụi mịn PM2.5 theo thông số hãng công bố ạ.")]))
    agent = judged_agent(model, fake, approve_mode="on")
    await agent.start_call("SA3", {"phone": "0984726714"}, "2026-10-15")
    reply = await agent.respond("SA3", "máy này lọc được bụi mịn không em")
    assert reply == "Dạ máy lọc được bụi mịn PM2.5 theo thông số hãng công bố ạ."
    assert "Không chuyển máy" in system_prompt(model)  # the correction note reached the regeneration prompt
    state = agent.graph.get_state({"configurable": {"thread_id": "SA3"}}).values
    assert not any(isinstance(m, ToolMessage) for m in state["messages"])  # handoff never ran
    assert state["judge_events"][0]["decision"]["action"] == "block" and state["guard_note"] == ""
    # a model that insists is refused again (BTC counts a handoff that reached the tool as over-escalation): fixed reply
    model2 = RecordingModel(messages=iter([AIMessage("", tool_calls=[HANDOFF]), AIMessage("", tool_calls=[{**HANDOFF, "id": "h2"}]),
                                           AIMessage("không được gọi tới")]))
    agent = judged_agent(model2, fake, approve_mode="on")
    await agent.start_call("SA4", {"phone": "0984726714"}, "2026-10-15")
    assert (await agent.respond("SA4", "máy này lọc được bụi mịn không em")).startswith("Dạ, em vẫn hỗ trợ mình được ạ")
    state = agent.graph.get_state({"configurable": {"thread_id": "SA4"}}).values
    assert [e["decision"]["action"] for e in state["judge_events"]] == ["block", "block_final"]
    assert not any(isinstance(m, ToolMessage) for m in state["messages"])  # never reached the tool → not in tool_calls


async def test_a_refused_order_on_the_closing_turn_says_goodbye_and_a_second_try_is_still_refused(monkeypatch, tmp_path):
    import json

    from core.backoffice.improve.feedback import issues
    from core.agent.prompts import CLOSING_CUE

    monkeypatch.setattr(issues, "ISSUES_FILE", tmp_path / "c5_issues.jsonl")

    order = {"name": "order__create", "id": "o1", "args": {"sku": "SKU-AP-Y", "qty": 1, "price_vnd": 5200000, "payment": "COD"}}

    async def fake(state, qs):
        return {"confirmed": 0.08, "same_order": 0.81}
    # closing turn, the model gives up after the block: the note asks for a goodbye, not a "please confirm"
    model = RecordingModel(messages=iter([AIMessage("", tool_calls=[order]), AIMessage("Dạ em chào chị ạ.")]))
    agent = judged_agent(model, fake, approve_mode="on")
    await agent.start_call("SO1", {"phone": "0984726714"}, "2026-10-15")
    assert await agent.respond("SO1", CLOSING_CUE) == "Dạ em chào chị ạ."
    assert "Lượt chốt: khách chưa đồng ý mua" in system_prompt(model)
    # a model that insists: the second call is refused too, the turn ends with the fixed reply, no order
    model2 = RecordingModel(messages=iter([AIMessage("", tool_calls=[order]), AIMessage("", tool_calls=[{**order, "id": "o2"}]),
                                           AIMessage("không được gọi tới")]))
    agent = judged_agent(model2, fake, approve_mode="on")
    await agent.start_call("SO2", {"phone": "0984726714"}, "2026-10-15")
    reply = await agent.respond("SO2", "lấy máy này nha em")
    assert reply.startswith("Dạ, em chưa tạo đơn ạ.")
    state = agent.graph.get_state({"configurable": {"thread_id": "SO2"}}).values
    assert [e["decision"]["action"] for e in state["judge_events"]] == ["block", "block_final"]
    assert not any(isinstance(m, ToolMessage) for m in state["messages"])
    # a C.5 ticket with the evidence a reviewer needs, phone masked
    ticket = json.loads((tmp_path / "c5_issues.jsonl").read_text(encoding="utf-8").splitlines()[0])
    assert ticket["source"] == "approve:block_final" and ticket["status"] == "open" and ticket["trace"]["session_id"] == "SO2"
    assert ticket["evidence"]["customer_said"] == "lấy máy này nha em" and ticket["evidence"]["customer_heard"].startswith("Dạ, em chưa tạo đơn")
    assert [c["decision"]["action"] for c in ticket["evidence"]["refused_calls"]] == ["block", "block_final"]
    assert ticket["evidence"]["refused_calls"][0]["judge_state"]["tool_call"]["args"]["sku"] == "SKU-AP-Y"
    assert "0984726714" not in json.dumps(ticket)


async def test_verify_checkpoint_on_blocks_a_risky_sentence_before_it_is_said():
    async def fake(state, qs):
        wrong = "5 ngày" in state["agent_reply"]
        return {"policy_number_claim": 0.95 if wrong else 0.05, "policy_number_in_evidence": 0.1}
    model = FakeToolModel(messages=iter([AIMessage("Dạ em chào chị. Chị được đổi trong 5 ngày ạ."),
                                         AIMessage("Dạ phần này em chưa có thông tin ạ.")]))
    agent = judged_agent(model, fake, approve_mode="off", verify_mode="on")
    agent.harness_filler = False
    await agent.start_call("SV1", {"phone": "0984726714"}, "2026-10-15")
    heard = "".join([piece async for piece in agent.respond_stream("SV1", "đổi trả được mấy hôm")])
    # the harmless first sentence is already said, the blocked one never is, the replacement follows
    assert heard.split("\n") == ["Dạ em chào chị.", "Dạ phần này em chưa có thông tin ạ."]
    await agent.turn_notes("SV1")
    state = agent.graph.get_state({"configurable": {"thread_id": "SV1"}}).values
    event = state["guard_events"][0]
    assert event["kinds"] == ["jev"] and event["judge"]["findings"] == ["unverified_policy_number"]


async def test_new_fanpage_caller_starts_without_a_phone_lookup():
    """J084: a new customer writes on Fanpage (no phone yet). start_call must not look up memory by `None`."""
    class NoPhoneMemory:
        async def new_customer_id(self, phone):
            raise AssertionError(f"phone lookup with {phone!r}")

    model = FakeToolModel(messages=iter([AIMessage("Dạ em chào chị ạ.")]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=NoPhoneMemory()), model=model,
                      decider=FakeDecider())
    assert await agent.start_call("SFB", {"fb_id": "fb.vy.109"}, "2026-10-17", "chat_fanpage") == {}
    state = (await agent.graph.aget_state({"configurable": {"thread_id": "SFB"}})).values
    assert state["customer"]["status"] == "unknown" and state["customer"]["source"] == "fb_id"
