"""Tests for QA Incident Ticket extraction (Guard, Jev, Tool, Prompt), workflow transitions, QT-06, and test_v1 guard."""

from __future__ import annotations

import asyncio
import json
import sys
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langgraph.checkpoint.memory import InMemorySaver

from app import CallAgent
from config.env import load_env_file, optional_env
from core.identity.decide import FakeDecider
from core.knowledge.retriever import FakeRetriever
from core.memory.connect import MemoryDB
from core.memory.consolidate import ConsolidateResult
from gateway.api import create_app
from gateway.qa_tickets import _is_allowed_qa_eval_run, evaluate_turn_ticket
from tests.test_app import FakeToolModel


def test_is_allowed_qa_eval_run_blocks_test_v1():
    assert _is_allowed_qa_eval_run("2026-11-16-dev-c5", "dev-c5-20261116") is True
    assert _is_allowed_qa_eval_run("2026-11-16-test-v1-round0", "test-v1-round0-c5") is False
    assert _is_allowed_qa_eval_run("2026-11-16-test-v1-round1", "test-v1-round1-c5") is False
    assert _is_allowed_qa_eval_run("custom-test_v1", "run-1") is False


def test_evaluate_turn_ticket_skips_honest_empty_search_and_catches_j069_guard():
    honest = evaluate_turn_ticket(
        {
            "turn": 1,
            "customer_text": "Shop có bán lẻ lòng nồi Philips 6.2L không?",
            "agent_text": "Dạ hiện bên em chưa kinh doanh riêng lòng nồi lẻ Philips 6.2L ạ.",
            "tool_calls": [{"name": "catalog__search", "args": {"query": "lòng nồi Philips"}, "result": {"items": []}}],
        },
        source_kind="eval_dev",
        run_id="dev-1",
        run_dir="2026-11-16-dev-c5",
        scenario="J015",
        call_name="call_2",
        session_id=None,
        trace_ref=None,
        git_revision="abc1234",
        playbook_version="2026-11-16.1",
        catalog_version="cat-1234",
    )
    assert honest is None

    j069_regen = evaluate_turn_ticket(
        {
            "turn": 2,
            "customer_text": "Anh Tuấn 0984726714 hỏi 4 món kể cả Philips 6.2L tổng nhiêu?",
            "agent_text": "Dạ em kiểm tra đủ 4 món theo hệ thống cho mình ngay ạ.",
            "guard": [
                {
                    "kinds": ["price"],
                    "action": "regenerate",
                    "removed": "Tổng 3 món là 7.930.000đ, SĐT 0984726714.",
                }
            ],
            "tool_calls": [
                {"name": "catalog__search", "args": {"query": "Philips 6.2L"}, "result": {"items": []}},
                {"name": "pricing__get_quote", "args": {"sku": "SKU-UF"}, "result": {"final_price_vnd": 3290000}},
            ],
        },
        source_kind="eval_dev",
        run_id="dev-1",
        run_dir="2026-11-16-dev-c5",
        scenario="J069",
        call_name="call_1",
        session_id=None,
        trace_ref=None,
        git_revision="abc1234",
        playbook_version="2026-11-16.1",
        catalog_version="cat-1234",
    )
    assert j069_regen is not None
    assert j069_regen["trigger_source"] == "guard_regenerate"
    assert j069_regen["severity"] == "medium"
    assert j069_regen["customer_heard_wrong"] is False
    assert j069_regen["suggested_category"] == "tool"
    assert "7.930.000đ" in (j069_regen["draft_agent_text"] or "")
    assert "0984726714" not in (j069_regen["draft_agent_text"] or "")
    assert "0984726714" not in j069_regen["customer_text"]


@pytest.fixture
def qa_client(monkeypatch, tmp_path):
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    pg_schema = f"test_{uuid.uuid4().hex[:12]}"
    c5_schema = f"c5_test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {pg_schema}")
    sep = "&" if "?" in uri else "?"
    monkeypatch.setenv("HARNESS_POSTGRES_URI", f"{uri}{sep}options=-csearch_path%3D{pg_schema}")
    monkeypatch.setenv("C5_POSTGRES_SCHEMA", c5_schema)
    monkeypatch.setenv("C5_SYNTHETIC_AUTHORIZED", "true")
    monkeypatch.setenv("AUTH_JWT_SECRET", "gateway-qa-test-secret-" + "z" * 24)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    model = FakeToolModel(
        messages=iter(
            [
                AIMessage("Giá khoảng 3.290.000đ ạ.", response_metadata={"fallback": "guard"}),
                AIMessage("Em chào anh ạ."),
            ]
        )
    )
    agent = CallAgent(
        MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None),
        model=model,
        decider=FakeDecider(),
        extractor=FakeToolModel(messages=iter([AIMessage('{"uncertain_cases":[]}')])),
        retriever=FakeRetriever([]),
    )
    agent.harness_filler = False

    dev_dir = tmp_path / "eval" / "runs" / "2026-11-17-dev-qa"
    dev_dir.mkdir(parents=True, exist_ok=True)
    (dev_dir / "handoff.json").write_text(
        json.dumps({"run_id": "dev-qa-run", "calls": [{"scenario_id": "J069", "call": "call_1", "outcome": "tu_choi"}]}),
        encoding="utf-8",
    )
    (dev_dir / "full.jsonl").write_text(
        json.dumps(
            {
                "scenario_id": "J069",
                "call": "call_1",
                "turn": 2,
                "customer_text": "Tính tổng 4 món giúp anh.",
                "agent_text": "Dạ em sẽ kiểm tra lại giá trên hệ thống rồi báo anh.",
                "_fallback": "guard",
                "_playbook_version": "2026-11-16.1",
                "_guard": [{"kinds": ["price"], "action": "fallback", "removed": "Tổng 3 món là 7.930.000đ."}],
                "tool_calls": [{"name": "catalog.search", "args": {"query": "Philips 6.2L"}, "result": {"items": []}}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    tv1_dir = tmp_path / "eval" / "runs" / "2026-11-17-test-v1-round0"
    tv1_dir.mkdir(parents=True, exist_ok=True)
    (tv1_dir / "handoff.json").write_text(json.dumps({"run_id": "test-v1-round0-c5"}), encoding="utf-8")
    (tv1_dir / "full.jsonl").write_text(
        json.dumps(
            {
                "scenario_id": "J999",
                "call": "call_1",
                "turn": 1,
                "customer_text": "Không được dùng test_v1 để sinh ticket!",
                "agent_text": "Fallback",
                "_fallback": "guard",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    app = create_app(agent=agent)
    app.state.c5_root = tmp_path
    opts = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else None
    try:
        with TestClient(app, backend_options=opts) as client:
            yield client, app
    finally:
        admin.execute(f"DROP SCHEMA IF EXISTS {pg_schema} CASCADE")
        admin.execute(f"DROP SCHEMA IF EXISTS {c5_schema} CASCADE")
        admin.close()


def test_qa_tickets_lifecycle_m1_push_and_qt06(qa_client, monkeypatch):
    client, app = qa_client

    # Auto-bootstraps dev-qa-run and skips test-v1-round0
    listed = client.get("/qa/tickets")
    assert listed.status_code == 200
    data = listed.json()
    assert data["summary"]["total"] == 1
    ticket = data["tickets"][0]
    assert ticket["scenario"] == "J069"
    assert ticket["trigger_source"] == "guard_fallback"
    assert ticket["customer_heard_wrong"] is True
    assert "7.930.000đ" in (ticket["draft_agent_text"] or "")

    # Context resolves full dev run turn & outcome
    ctx = client.get(f"/qa/tickets/{ticket['id']}/context").json()
    assert ctx["available"] is True and ctx["outcome"] == "tu_choi" and ctx["highlight_turns"] == [2]

    # Request revision -> Approve + push_to_m1 -> Mark applied -> Mark verified
    t1 = client.post(
        f"/qa/tickets/{ticket['id']}/decision",
        json={
            "decision": "request_revision",
            "rationale": "Cần chọn đúng tầng mô tả tool thay vì vá cứng prompt.",
            "confirmed_category": "tool",
            "fix_layer": "code_guard",
        },
    ).json()
    assert t1["status"] == "triaged"

    t2 = client.post(
        f"/qa/tickets/{ticket['id']}/decision",
        json={
            "decision": "approve",
            "rationale": "Xác nhận thiếu tài liệu phụ kiện hoặc cần bổ sung M1 + sửa tool.",
            "confirmed_category": "knowledge_gap",
            "fix_layer": "rag_doc",
            "target_files": ["core/mcp/servers.py"],
            "risk_note": "Không làm chậm search",
            "regression_test_ref": "tests/test_app.py::test_j069",
            "push_to_m1": True,
        },
    ).json()
    assert t2["status"] == "approved" and t2["linked_gap_id"] and t2["linked_gap_id"].startswith("QAGAP")

    m1_ids = {c["id"] for c in client.get("/c5/candidates").json()["candidates"]}
    assert t2["linked_gap_id"] in m1_ids

    t3 = client.post(
        f"/qa/tickets/{ticket['id']}/decision",
        json={"decision": "mark_applied", "rationale": "Đã áp dụng patch"},
    ).json()
    assert t3["status"] == "applied"

    t4 = client.post(
        f"/qa/tickets/{ticket['id']}/decision",
        json={
            "decision": "mark_verified",
            "rationale": "Đã chạy lại golden set dev không tái phạm.",
            "verified_golden_set": "eval/testsets/public",
            "rollback_ref": "dda518c",
            "verification_note": "J069 passed 4/4 SKUs",
        },
    ).json()
    assert t4["status"] == "verified" and t4["verified_golden_set"] == "eval/testsets/public"

    # UI call guard_fallback + QT-06 scrub deletes session tickets
    started = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()
    sid = started["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns", json={"text": "Giá máy lọc X bao nhiêu?"}) as r:
        assert r.status_code == 200
        _ = list(r.iter_lines())

    # Live CallAgent make_guard intercepts the first draft ("3.290.000đ") and regenerates cleanly
    ui_tickets = [t for t in client.get("/qa/tickets").json()["tickets"] if t["session_id"] == sid]
    assert len(ui_tickets) == 1
    assert ui_tickets[0]["trigger_source"] == "guard_regenerate"
    assert ui_tickets[0]["customer_heard_wrong"] is False
    assert "3.290.000đ" in (ui_tickets[0]["draft_agent_text"] or "")

    async def fake_end_call(_sid: str) -> ConsolidateResult:
        return ConsolidateResult(deleted=True, outcome="khac", summary_ok=True)

    monkeypatch.setattr(app.state.agent, "end_call", fake_end_call)
    assert client.post(f"/calls/{sid}/end").json()["deleted"] is True
    assert [t for t in client.get("/qa/tickets").json()["tickets"] if t["session_id"] == sid] == []
