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
            AIMessage("Dạ em chào chị nha."),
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


def test_copilot_edits_assists_and_usage(client):  # noqa: F811
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()["session_id"]
    base = f"/calls/{sid}/copilot"
    client.put(f"/calls/{sid}/mode", json={"mode": "copilot"})
    assert client.post(f"{base}/revise", json={"text": "Dạ", "hint": "Ngắn hơn"}).json()["detail"]["code"] == "no_open_turn"
    client.post(f"{base}/suggest", json={"text": "alo em"})
    client.post(f"{base}/send", json={"text": "Dạ chị cần em tư vấn mẫu nào ạ?"})

    draft = client.post(f"{base}/suggest", json={"text": "10h mai gọi lại chị"}).json()["pending"]
    cid = draft["actions"][0]["id"]
    bad = client.post(f"{base}/decide", json={"approve": True, "edits": {cid: {"callback_at": "x"}}})
    assert bad.status_code == 409 and bad.json()["detail"]["code"] == "bad_edit" and "ngày và giờ" in bad.json()["detail"]["message"]
    draft = client.post(f"{base}/decide", json={"approve": True, "edits": {cid: {"callback_at": "2026-10-16T15:00"}}}).json()["pending"]
    assert draft["text"] == "Dạ em chào chị ạ."  # the guard dropped "10 giờ sáng mai": another time is booked
    out = client.post(f"{base}/revise", json={"text": "Em chào chị.", "hint": "Nhẹ nhàng hơn"})
    assert out.status_code == 200 and out.json() == {"text": "Dạ em chào chị nha.", "findings": []}
    row = client.post(f"{base}/send", json={"text": "Dạ em chào chị nha.", "acknowledged": True}).json()["turn"]
    assert row["copilot"]["assists"] == ["tone"]
    assert row["copilot"]["actions"] == [{"tool": "schedule__callback", "approved": True, "edited": ["callback_at"]}]
    assert "2026-10-16T15:00" in str(row["tool_calls"][0]["result"])

    used = client.get("/dashboard/ops").json()["copilot"]
    assert used["total"]["turns"] == 2 and used["total"]["as_is"] == 1 and used["total"]["edited"] == 1
    assert used["total"]["tones"] == 1 and used["total"]["approved_edited"] == 1
    assert [s["author"] for s in used["staff"]] == [None]


def test_copilot_turn_names_the_logged_in_staff_member_with_the_gate_off(client):  # noqa: F811
    auth = client.app.state.auth
    client.portal.call(auth.create_user, "an", "an@example.com", "matkhau123", "Nguyễn Văn An")
    token = client.post("/auth/login", json={"login": "an", "password": "matkhau123"}).json()["access_token"]
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()["session_id"]
    client.put(f"/calls/{sid}/mode", json={"mode": "copilot"})
    client.post(f"/calls/{sid}/copilot/suggest", json={"text": "alo em"})
    row = client.post(f"/calls/{sid}/copilot/send", json={"text": "Dạ em nghe ạ."}, headers={"Authorization": f"Bearer {token}"}).json()["turn"]
    assert row["copilot"]["author"] == "Nguyễn Văn An"
    assert client.get("/dashboard/ops").json()["copilot"]["staff"][0]["author"] == "Nguyễn Văn An"
