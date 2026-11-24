"""Copilot turns of `CallAgent` with a fake model: nothing is sent or written until a staff member says so."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from app import CallAgent, CopilotError
from core.agent import guard
from core.agent.copilot import PENDING
from tests.test_app import RecordingModel, make_agent

SID = {"configurable": {"thread_id": "S1"}}


def call(name: str, cid: str = "c1", text: str = "", **args) -> AIMessage:
    return AIMessage(text, tool_calls=[{"name": name, "args": args, "id": cid}])


QUOTE = dict(sku="SKU-AP-X")
BOOK = dict(callback_at="2026-10-16T10:00", note="gọi lại")


async def start(*replies: AIMessage) -> tuple[CallAgent, RecordingModel]:
    model = RecordingModel(messages=iter(replies))
    agent = make_agent(model)
    await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
    return agent, model


async def messages(agent: CallAgent) -> list:
    return (await agent.graph.aget_state(SID)).values["messages"]


def ran(msgs: list) -> list[str]:
    return [m.name for m in msgs if isinstance(m, ToolMessage)]


async def test_draft_reads_but_sends_nothing_then_send_keeps_the_tool_results():
    agent, _ = await start(call("pricing__get_quote", text="Dạ em kiểm tra ạ.", **QUOTE),
                           AIMessage("Dạ mẫu này giá 4.890.000đ ạ."))
    draft = await agent.suggest("S1", "AirPure X giá bao nhiêu em")
    assert draft["kind"] == "reply" and draft["text"] == "Dạ mẫu này giá 4.890.000đ ạ." and draft["error"] is None
    msgs = await messages(agent)
    assert msgs[-1].response_metadata["copilot"] == PENDING["copilot"] and ran(msgs) == ["pricing__get_quote"]
    with pytest.raises(CopilotError, match="draft_pending"):
        await agent.suggest("S1", "alo")

    sent = await agent.send_reply("S1", "Dạ mẫu này giá 4.890.000đ ạ.")
    assert sent["edited"] is False
    msgs = await messages(agent)
    assert await agent.pending("S1") is None and "author" not in msgs[-1].response_metadata
    assert ran(msgs) == ["pricing__get_quote"]
    assert not any(isinstance(m, AIMessage) and m.tool_calls and m.text for m in msgs)  # the filler was never heard
    assert (await agent.turn_notes("S1"))["1"]  # observe ran on the sent text


async def test_edited_reply_replaces_the_draft_and_is_not_a_source_for_amounts():
    agent, _ = await start(AIMessage("Dạ chị cần em tư vấn mẫu nào ạ?"))
    await agent.suggest("S1", "alo em")
    sent = await agent.send_reply("S1", "Dạ mẫu đó 3.333.000đ nha chị.", author="An")
    msgs = await messages(agent)
    assert sent["edited"] and sent["suggested"] == "Dạ chị cần em tư vấn mẫu nào ạ?"
    assert [m.text for m in msgs if isinstance(m, AIMessage)] == ["Dạ mẫu đó 3.333.000đ nha chị."]
    assert msgs[-1].response_metadata["author"] == "staff" and msgs[-1].response_metadata["staff"] == "An"
    assert 3_333_000 not in guard.grounded(msgs)


async def test_write_tool_waits_for_approval():
    agent, _ = await start(call("schedule__callback", **BOOK), AIMessage("Dạ em đã đặt lịch 10 giờ sáng mai ạ."))
    draft = await agent.suggest("S1", "10h sáng mai gọi lại chị nha")
    assert draft["kind"] == "action" and draft["actions"][0]["tool"] == "schedule__callback"
    assert {f["label"] for f in draft["actions"][0]["fields"]} >= {"Giờ gọi lại"}
    assert ran(await messages(agent)) == []  # not booked yet
    with pytest.raises(CopilotError, match="draft_pending"):
        await agent.suggest("S1", "alo")

    draft = await agent.decide("S1", approve=True)
    assert draft["kind"] == "reply" and "đặt lịch" in draft["text"]
    assert ran(await messages(agent)) == ["schedule__callback"]
    await agent.send_reply("S1", draft["text"])
    assert (await agent.tool_outcome("S1"))["outcome"] == "hen_goi_lai"


async def test_refused_write_tool_never_runs():
    agent, model = await start(call("schedule__callback", **BOOK), AIMessage("Dạ chị muốn em gọi lại lúc nào ạ?"))
    await agent.suggest("S1", "để chị xem thêm")
    draft = await agent.decide("S1", approve=False, reason="khách chưa hẹn giờ")
    assert draft["kind"] == "reply" and ran(await messages(agent)) == []
    assert "khách chưa hẹn giờ" in str(model.seen[-1][-1].content)
    await agent.send_reply("S1", draft["text"])
    assert (await agent.tool_outcome("S1"))["outcome"] is None


async def test_own_words_instead_of_the_action_drops_it():
    agent, _ = await start(call("schedule__callback", **BOOK))
    await agent.suggest("S1", "để chị xem thêm")
    await agent.send_reply("S1", "Dạ chị cứ xem thêm nha.")
    msgs = await messages(agent)
    assert ran(msgs) == [] and not any(getattr(m, "tool_calls", None) for m in msgs)
    assert await agent.pending("S1") is None


async def test_rewrite_passes_the_hint_and_replaces_the_draft():
    agent, model = await start(AIMessage("Dạ bản nháp dài."), AIMessage("Dạ ngắn."))
    await agent.suggest("S1", "alo em")
    draft = await agent.rewrite("S1", "ngắn hơn")
    assert draft["text"] == "Dạ ngắn." and "ngắn hơn" in str(model.seen[-1][-1].content)
    assert [m.text for m in await messages(agent) if isinstance(m, AIMessage)] == ["Dạ ngắn."]


async def test_check_reply_flags_wrong_amounts_and_unbooked_claims():
    agent, _ = await start(AIMessage("Dạ chị cần mẫu nào ạ?"))
    await agent.suggest("S1", "alo em")
    found = {f["kind"]: f["severity"] for f in await agent.check_reply("S1", "Dạ giá 3.333.000đ, em đã tạo đơn cho chị rồi ạ.")}
    assert found == {"price": "error", "unbooked": "error"}
    assert await agent.check_reply("S1", "Dạ chị cần em hỗ trợ gì ạ?") == []
    assert await agent.check_reply("S1", "Dạ em là nhân viên thật của shop ạ.") == []  # the sender is a person


async def test_check_reply_cites_the_policy_rule():
    agent, _ = await start(AIMessage("Dạ chị cần mẫu nào ạ?"))
    await agent.suggest("S1", "alo em")
    found = {f["kind"]: f for f in await agent.check_reply("S1", "Em giảm thêm 5% và freeship mọi đơn nhé, 22h em gọi lại")}
    assert {"self_discount", "freeship", "callback_hours"} <= set(found)
    assert all(found[k]["severity"] == "error" for k in ("self_discount", "freeship", "callback_hours"))
    assert found["self_discount"]["source"]["chunk_id"] == "KM-06"


async def test_auto_turn_after_copilot_turns_and_end_call_drops_an_unsent_draft():
    agent, _ = await start(AIMessage("Dạ nháp một."), AIMessage("Dạ em chào chị ạ."), AIMessage("Dạ nháp hai."))
    await agent.suggest("S1", "alo em")
    await agent.send_reply("S1", "Dạ nháp một.")
    assert await agent.respond("S1", "chào em") == "Dạ em chào chị ạ."
    await agent.suggest("S1", "còn gì nữa không")
    await agent.end_call("S1")
    msgs = await messages(agent)
    assert isinstance(msgs[-1], HumanMessage) and "Dạ nháp hai." not in [m.text for m in msgs]


async def test_failed_model_leaves_the_turn_open_for_the_staff():
    class Broken(RecordingModel):
        async def ainvoke(self, *a, **k):
            raise RuntimeError("down")

    agent = make_agent(Broken(messages=iter([])))
    agent._copilot_parts["model"] = Broken(messages=iter([]))
    await agent.start_call("S1", {"phone": "0984726714"}, "2026-10-15")
    import core.agent.nodes as nodes
    nodes_retries, nodes.MODEL_RETRIES = nodes.MODEL_RETRIES, 0
    try:
        draft = await agent.suggest("S1", "alo em")
    finally:
        nodes.MODEL_RETRIES = nodes_retries
    assert draft["kind"] == "reply" and draft["fallback"] == "llm_error"  # the fixed apology, shown as a failed draft
    sent = await agent.send_reply("S1", "Dạ em chào chị ạ.")
    assert sent["text"] == "Dạ em chào chị ạ." and await agent.pending("S1") is None
