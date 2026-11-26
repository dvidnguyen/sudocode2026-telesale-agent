"""Context compression of long calls and cutting an interrupted reply (C.2 M2)."""

from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage

from app import INTERRUPTED, heard_prefix
from core.agent.nodes import EARLIER_MAX_CHARS, compress, window
from tests.test_app import RecordingModel, make_agent


def test_short_history_is_untouched():
    lines = ["KH: alo", "AG: Dạ em nghe ạ."]
    assert compress(lines) is lines


def test_long_history_drops_small_talk_first_and_keeps_numbers_and_decisions():
    lines = ["KH: Chị chốt mẫu 4.890.000đ, giao [ADDRESS_1]"]
    for i in range(80):
        lines += [f"KH: ừ em nói tiếp đi chị đang nghe đây nha {'a' * 30}", f"AG: Dạ vâng ạ, em rất vui được hỗ trợ chị {'b' * 30}."]
    out = compress(lines)
    assert sum(map(len, out)) <= EARLIER_MAX_CHARS + 80
    assert lines[0] in out and out[0].startswith("(đã lược")


def test_very_long_history_keeps_the_newest_key_lines_within_the_budget():
    lines = [f"AG: Dạ mẫu số {i} giá {i}.000.000đ ạ. {'Máy chạy êm và tiết kiệm điện lắm ạ. ' * 4}" for i in range(1, 60)]
    out = compress(lines, 1_000)
    assert sum(map(len, out)) <= 1_100 and "59.000.000đ" in out[-1] and "tiết kiệm điện" not in out[-1]


def test_window_still_cuts_at_a_customer_turn():
    messages = [m for i in range(20) for m in (HumanMessage(f"giá {i}?"), AIMessage(f"{i} đồng"))]
    earlier, recent = window(messages, turns=5)
    assert len(recent) == 10 and recent[0].text == "giá 15?" and earlier[0] == "KH: giá 0?"


def test_heard_prefix_is_by_words():
    full = "Dạ mẫu này giá 4.890.000đ ạ."
    assert heard_prefix(full, "dạ mẫu  này") == "Dạ mẫu này"
    assert heard_prefix(full, "") == "" and heard_prefix(full, "khác hẳn") == ""


async def test_interrupted_reply_keeps_only_what_was_heard_and_is_observed_again():
    agent = make_agent(RecordingModel(messages=iter([AIMessage("Dạ em chào chị, em có thể tư vấn kỹ hơn cho mình về mẫu này ạ."),
                                                     AIMessage("Dạ em nghe ạ.")])))
    config = {"configurable": {"thread_id": "S1"}}
    await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
    await agent.respond("S1", "alo em")
    full = (await agent.graph.aget_state(config)).values["messages"][-1].text
    heard = " ".join(full.split()[:3])
    stored = await agent.cut_reply("S1", heard)
    last = (await agent.graph.aget_state(config)).values["messages"][-1]
    assert last.text == stored == f"{heard} {INTERRUPTED}" and last.response_metadata["interrupted"] is True
    assert "1" in await agent.turn_notes("S1")
    assert await agent.cut_reply("S1", "") == INTERRUPTED
    assert await agent.respond("S1", "khoan em") == "Dạ em nghe ạ."


async def test_a_reply_heard_to_the_end_is_not_marked():
    agent = make_agent(RecordingModel(messages=iter([AIMessage("Dạ em chào chị ạ.")])))
    await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
    reply = await agent.respond("S1", "alo em")
    assert await agent.cut_reply("S1", reply) == reply
