from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from core.agent.nodes import _prompt, window
from core.agent.prompts import call_block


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
    head, tail = prompt[0].content, prompt[-1].content  # static head; per-turn tail (older turns, docs, note) last
    assert "Thứ Bảy, 17/10/2026" in head and "## Đầu cuộc gọi" not in head
    assert isinstance(prompt[-1], SystemMessage) and "KH: khách 0" in tail and '{"in_stock"' not in tail
    assert sum(isinstance(m, HumanMessage) for m in prompt) == 16


def test_no_date_no_block():
    assert call_block(None) == ""


def test_system_prompt_is_frame_plus_versioned_playbook(tmp_path):
    from core.agent import prompts

    assert prompts.SYSTEM_PROMPT.startswith(prompts.FRAME)
    assert f"playbook {prompts.PLAYBOOK_VERSION}" in prompts.SYSTEM_PROMPT and prompts.PLAYBOOK_VERSION != "unversioned"
    assert "handoff__transfer NGAY" in prompts.SYSTEM_PROMPT  # a rule that lives in config/playbook.md, not in code
    assert "File này là luật nghiệp vụ" not in prompts.SYSTEM_PROMPT  # the explanatory paragraph stays out
    custom = tmp_path / "pb.md"
    custom.write_text("---\nversion: test.1\n---\n# x\nmở đầu\n\n## Luật A\n- chỉ nói một câu\n", encoding="utf-8")
    version, rules = prompts.load_playbook(custom)
    assert version == "test.1" and rules == "## Luật A\n- chỉ nói một câu\n"
