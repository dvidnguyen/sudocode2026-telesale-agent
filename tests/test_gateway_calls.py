"""`/calls/*` and `/customers/*/timeline` through the ASGI app with a fake-model `CallAgent` (no provider key).
The lifespan still opens the auth pool (real Postgres, throwaway schema; skips when unreachable)."""

from __future__ import annotations

import json
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from config.env import load_env_file, optional_env
from core.identity.decide import FakeDecider
from core.memory.connect import MemoryDB
from gateway.api import create_app
from tests.test_app import FakeToolModel


def fake_agent() -> CallAgent:
    model = FakeToolModel(messages=iter([
        AIMessage("", tool_calls=[{"name": "inventory__check", "args": {"sku": "SKU-AP-Y"}, "id": "c1"}]),
        AIMessage("Dạ mẫu này đang có sẵn ạ."),
        AIMessage("Dạ em chào chị, hẹn gặp lại ạ."),
    ]))
    agent = CallAgent(MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None), model=model, decider=FakeDecider())
    agent.harness_filler = False
    return agent


@pytest.fixture
def client(monkeypatch):
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in uri else "?"
    monkeypatch.setenv("HARNESS_POSTGRES_URI", f"{uri}{sep}options=-csearch_path%3D{schema}")
    monkeypatch.setenv("AUTH_JWT_SECRET", "gateway-test-secret-" + "g" * 32)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    try:
        with TestClient(create_app(agent=fake_agent())) as c:
            yield c
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


def sse(client: TestClient, session_id: str, text: str) -> list[dict]:
    with client.stream("POST", f"/calls/{session_id}/turns", json={"text": text}) as r:
        assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
        return [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]


def test_call_lifecycle_over_http(client):
    r = client.post("/calls", json={"identity": {"phone": "0984726714"}})
    assert r.status_code == 200, r.text
    started = r.json()
    sid = started["session_id"]
    assert started["customer"]["status"] == "known" and started["customer"]["name"] == "Hoa"
    assert started["brief"] == {}  # memory off in the fake agent: no Call Brief
    assert "0984726714" not in json.dumps(started["customer"])  # the phone is never echoed in the customer block

    events = sse(client, sid, "AirPure Y còn hàng không em")
    chunks = [e["chunk"] for e in events if "chunk" in e]
    done = events[-1]
    assert "".join(chunks).strip() == "Dạ mẫu này đang có sẵn ạ." and done["done"] is True
    row = done["turn"]
    assert row["turn"] == 1 and [c["name"] for c in row["tool_calls"]] == ["inventory__check"]
    assert row["tool_calls"][0]["result"]["in_stock"] is True and row["ttft_ms"] is not None and row["guard"] == []

    calls = client.get("/calls").json()["calls"]
    assert [c["session_id"] for c in calls] == [sid] and calls[0]["n_turns"] == 1 and calls[0]["ended"] is False
    assert calls[0]["last_text"] == "Dạ mẫu này đang có sẵn ạ." and calls[0]["assignee"] is None
    assert client.patch(f"/calls/{sid}", json={"assignee": "Nguyễn Văn An"}).json()["assignee"] == "Nguyễn Văn An"
    assert client.patch(f"/calls/{sid}", json={"assignee": None}).json()["assignee"] is None

    trace = client.get(f"/calls/{sid}/trace").json()
    assert trace["turns"][0]["agent_text"] == "Dạ mẫu này đang có sẵn ạ." and trace["turns"][0]["intent"] is not None

    assert client.get("/customers/C001/timeline").json() == {"episodes": [], "events": []}  # memory off

    ended = client.post(f"/calls/{sid}/end").json()
    assert ended["written"] is False and ended["writes"] == []
    assert client.post(f"/calls/{sid}/turns", json={"text": "alo"}).status_code == 409
    assert client.get(f"/calls/{sid}").json()["ended"] is True


def test_unknown_call_and_bad_identity(client):
    assert client.get("/calls/nope").status_code == 404
    assert client.post("/calls", json={"identity": {}}).status_code == 400
    with client.stream("POST", "/calls/nope/turns", json={"text": "alo"}) as r:
        assert r.status_code == 404


def test_calls_need_a_login_when_the_gate_is_on(client, monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    r = client.post("/calls", json={"identity": {"phone": "0984726714"}})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "unauthenticated"


def test_turn_steps_and_console_helpers(client):
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}, "channel": "hotline"}).json()["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns?steps=1", json={"text": "mẫu SKU-AP-Y còn hàng không"}) as r:
        events = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]
    nodes = [e["step"]["node"] for e in events if "step" in e]
    assert nodes[0] == "perceive" and "turn" in nodes and "guard" in nodes
    assert events[-1].get("done") is True
    assert not any("step" in e for e in sse(client, sid, "cảm ơn")), "steps only with ?steps=1"

    opts = client.get("/console/options").json()
    assert {c["id"] for c in opts["channels"]} == {"hotline", "zalo_oa", "chat_fanpage"}
    assert len(opts["crm"]) == 50 and "phone" in opts["crm"][0]
    crm_phones = {c["phone"] for c in opts["crm"]}
    fresh = client.post("/console/fresh-identity", json={"kind": "phone"}).json()
    assert fresh["value"].startswith("09") and len(fresh["value"]) == 10 and fresh["value"] not in crm_phones
    assert client.post("/console/fresh-identity", json={"kind": "bogus"}).status_code == 400
    assert client.put("/console/asr", json={"model": "nope"}).status_code == 400
