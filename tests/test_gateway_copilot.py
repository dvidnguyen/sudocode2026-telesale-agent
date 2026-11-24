"""Copilot over HTTP with a fake-model agent (real Postgres, throwaway schema; skips when unreachable)."""

from __future__ import annotations

import pytest
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from core.identity.decide import FakeDecider
from core.memory.connect import MemoryDB
from tests import test_gateway_calls
from tests.test_app import FakeToolModel
from tests.test_gateway_calls import client  # noqa: F401 (fixture)

BOOK = {"callback_at": "2026-10-16T10:00"}


@pytest.fixture(autouse=True)
def agent(monkeypatch):
    def build() -> CallAgent:
        model = FakeToolModel(messages=iter([
            AIMessage("Dạ chị cần em tư vấn mẫu nào ạ?"),
            AIMessage("", tool_calls=[{"name": "schedule__callback", "args": BOOK, "id": "c1"}]),
            AIMessage("Dạ em đã đặt lịch 10 giờ sáng mai ạ."),
            AIMessage("Dạ em chào chị ạ."),
        ]))
        return CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model, decider=FakeDecider())

    monkeypatch.setattr(test_gateway_calls, "fake_agent", build)


def test_copilot_turns_over_http(client):  # noqa: F811
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()["session_id"]
    base = f"/calls/{sid}/copilot"
    assert client.post(f"{base}/suggest", json={"text": "alo"}).json()["detail"]["code"] == "auto_mode"
    assert client.put(f"/calls/{sid}/mode", json={"mode": "copilot"}).json() == {"mode": "copilot"}
    assert client.post(f"/calls/{sid}/turns", json={"text": "alo"}).json()["detail"]["code"] == "copilot_mode"
    assert client.post(f"/calls/{sid}/voice/turn", content=b"x").status_code == 409

    draft = client.post(f"{base}/suggest", json={"text": "alo em"}).json()["pending"]
    assert draft["kind"] == "reply" and client.get(f"/calls/{sid}").json()["turns"] == []  # nothing sent yet
    assert client.post(f"{base}/suggest", json={"text": "alo"}).json()["detail"]["code"] == "draft_pending"
    assert client.put(f"/calls/{sid}/mode", json={"mode": "auto"}).status_code == 409

    wrong = "Dạ mẫu đó 3.333.000đ ạ."
    assert client.post(f"{base}/check", json={"text": wrong}).json()["findings"][0]["kind"] == "price"
    refused = client.post(f"{base}/send", json={"text": wrong})
    assert refused.status_code == 422 and refused.json()["detail"]["findings"][0]["severity"] == "error"
    row = client.post(f"{base}/send", json={"text": "Dạ em nghe chị ơi.", "acknowledged": False}).json()["turn"]
    assert row["agent_text"] == "Dạ em nghe chị ơi." and row["copilot"]["edited"] is True
    assert row["copilot"]["suggested"] == "Dạ chị cần em tư vấn mẫu nào ạ?" and row["ttft_ms"] is None

    draft = client.post(f"{base}/suggest", json={"text": "10h mai gọi lại chị"}).json()["pending"]
    assert draft["kind"] == "action" and client.get(base).json()["pending"]["kind"] == "action"
    assert client.post(f"{base}/rewrite", json={"hint": "ngắn"}).json()["detail"]["code"] == "no_draft"
    draft = client.post(f"{base}/decide", json={"approve": True}).json()["pending"]
    assert draft["kind"] == "reply"
    assert client.post(f"{base}/decide", json={"approve": True}).json()["detail"]["code"] == "not_an_action"
    row = client.post(f"{base}/send", json={"text": draft["text"]}).json()["turn"]
    assert row["turn"] == 2 and row["copilot"]["edited"] is False
    assert [c["name"] for c in row["tool_calls"]] == ["schedule__callback"]

    assert client.post(f"{base}/send", json={"text": "Dạ"}).json()["detail"]["code"] == "no_open_turn"
    assert client.put(f"/calls/{sid}/mode", json={"mode": "auto"}).json() == {"mode": "auto"}
    assert client.post(f"{base}/suggest", json={"text": " "}).status_code in (409, 422)
    assert test_gateway_calls.sse(client, sid, "chào em")[-1]["turn"]["turn"] == 3
    trace = client.get(f"/calls/{sid}/trace").json()["turns"]
    assert [bool(t["note_source"]) for t in trace] == [True, True, True]  # notes line up with the rows


def test_copilot_unknown_and_ended_calls(client):  # noqa: F811
    assert client.get("/calls/nope/copilot").status_code == 404
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()["session_id"]
    client.post(f"/calls/{sid}/end")
    assert client.put(f"/calls/{sid}/mode", json={"mode": "copilot"}).status_code == 409
