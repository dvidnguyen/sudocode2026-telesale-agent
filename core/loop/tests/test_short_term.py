from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.loop.nodes import _prompt, window
from core.loop.prompts import call_block


def call(turns: int) -> list:
    """`turns` customer turns; each has a tool call + result before the reply."""
    out = []
    for i in range(turns):
        out += [HumanMessage(f"khách {i}"),
                AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-AP-X"}, "id": f"c{i}"}]),
                ToolMessage('{"in_stock": true}', tool_call_id=f"c{i}"), AIMessage(f"agent {i}")]
    return out


def test_short_call_is_kept_whole():
    messages = call(3)
    assert window(messages, turns=3) == ([], messages)


def test_long_call_keeps_recent_turns_and_older_text_without_tool_results():
    earlier, recent = window(call(5), turns=2)
    assert earlier == ["KH: khách 0", "AG: agent 0", "KH: khách 1", "AG: agent 1", "KH: khách 2", "AG: agent 2"]
    assert isinstance(recent[0], HumanMessage) and recent[0].text == "khách 3"
    calls = {c["id"] for m in recent if isinstance(m, AIMessage) for c in m.tool_calls}
    assert calls == {m.tool_call_id for m in recent if isinstance(m, ToolMessage)}  # no pair split


def test_prompt_has_call_date_with_weekday_and_older_turns():
    prompt = _prompt(None, call(20), on="2026-10-17")
    system = prompt[0].content
    assert "Thứ Bảy, 17/10/2026" in system
    assert "KH: khách 0" in system and '{"in_stock"' not in system.split("## Đầu cuộc gọi")[1]
    assert sum(isinstance(m, HumanMessage) for m in prompt) == 16


def test_no_date_no_block():
    assert call_block(None) == ""
