"""Integration tests for Gateway C.5 endpoints, turn feedback, QT-06 privacy scrubbing, and regression review."""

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
from gateway.api import create_app
from tests.test_app import FakeToolModel


def _c5_agent() -> CallAgent:
    model = FakeToolModel(
        messages=iter(
            [
                AIMessage("Hiện em chưa có thông tin về màng lọc RO model K100 ạ."),
                AIMessage("Dạ em chào chị, hẹn gặp lại ạ."),
            ]
        )
    )
    extractor = FakeToolModel(messages=iter([AIMessage('{"uncertain_cases":[]}')]))
    agent = CallAgent(
        MemoryDB(checkpointer=InMemorySaver(), long_term_memory=None),
        model=model,
        decider=FakeDecider(),
        extractor=extractor,
        retriever=FakeRetriever([]),
    )
    agent.harness_filler = False
    return agent


@pytest.fixture
def c5_client(monkeypatch, tmp_path):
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
    monkeypatch.setenv("AUTH_JWT_SECRET", "gateway-c5-test-secret-" + "x" * 24)
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")

    app = create_app(agent=_c5_agent())
    app.state.c5_root = tmp_path
    opts = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else None
    try:
        with TestClient(app, backend_options=opts) as client:
            yield client, app, tmp_path
    finally:
        admin.execute(f"DROP SCHEMA IF EXISTS {pg_schema} CASCADE")
        admin.execute(f"DROP SCHEMA IF EXISTS {c5_schema} CASCADE")
        admin.close()


def test_c5_disabled_returns_503(monkeypatch, tmp_path):
    load_env_file()
    uri = optional_env("HARNESS_POSTGRES_URI", "")
    if not uri:
        pytest.skip("HARNESS_POSTGRES_URI not set")
    pg_schema = f"test_{uuid.uuid4().hex[:12]}"
    try:
        admin = psycopg.connect(uri, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as exc:
        pytest.skip(f"cannot connect to Postgres: {exc}")
    admin.execute(f"CREATE SCHEMA {pg_schema}")
    sep = "&" if "?" in uri else "?"
    monkeypatch.setenv("HARNESS_POSTGRES_URI", f"{uri}{sep}options=-csearch_path%3D{pg_schema}")
    monkeypatch.setenv("C5_SYNTHETIC_AUTHORIZED", "false")
    monkeypatch.setenv("AUTH_JWT_SECRET", "gateway-c5-disabled-" + "y" * 24)
    opts = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else None
    try:
        with TestClient(create_app(agent=_c5_agent()), backend_options=opts) as client:
            r = client.get("/c5/summary")
            assert r.status_code == 503 and r.json()["detail"]["code"] == "c5_disabled"
    finally:
        admin.execute(f"DROP SCHEMA IF EXISTS {pg_schema} CASCADE")
        admin.close()


def test_c5_full_ui_loop_review_publish_regression_and_rounds(c5_client):
    client, app, root = c5_client

    # Start call -> stream uncertainty turn -> give thumbs down + create gap -> end call
    started = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()
    sid = started["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns", json={"text": "Màng lọc RO model K100 giá bao nhiêu em?"}) as r:
        assert r.status_code == 200
        events = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]
    assert events[-1]["done"] is True

    fb = client.post(
        f"/calls/{sid}/turns/1/feedback",
        json={
            "vote": "down",
            "reason": "thieu_kien_thuc",
            "note": "Khách hỏi mã K100, SĐT 0984726714",
            "create_gap": True,
        },
    )
    assert fb.status_code == 200
    fb_body = fb.json()
    assert fb_body["vote"] == "down" and "0984726714" not in (fb_body["note"] or "")
    case_id = fb_body["proposed_case_id"]
    assert case_id and case_id.startswith("UIGAP")

    # End call: triggers C5Pipeline.finish + returns C5 summary
    ended = client.post(f"/calls/{sid}/end").json()
    assert ended["c5"]["status"] == "completed" and ended["c5"]["candidates"] >= 1

    # Feedback persists on GET /calls/{id} and /calls/{id}/trace
    call_detail = client.get(f"/calls/{sid}").json()
    assert call_detail["turns"][0]["feedback"]["vote"] == "down"
    trace_detail = client.get(f"/calls/{sid}/trace").json()
    assert trace_detail["turns"][0]["feedback"]["proposed_case_id"] == case_id

    # Summary & candidate list show both manual UIGAP and automatic ABSTAIN candidate
    cands = client.get("/c5/candidates").json()["candidates"]
    by_id = {c["id"]: c for c in cands}
    assert case_id in by_id and by_id[case_id]["approved"] is False

    # Review & publish UIGAP
    rev = client.post(
        f"/c5/candidates/{case_id}/review",
        json={
            "category": "knowledge_gap",
            "rationale": "Chưa có giá lẻ màng RO K100 trong catalog.",
            "answer": "Hiện shop chưa kinh doanh lẻ màng RO model K100.",
            "source": "BTC catalog/products.json",
        },
    )
    assert rev.status_code == 200 and rev.json()["approved"] is True

    pub = client.post(f"/c5/candidates/{case_id}/publish")
    assert pub.status_code == 200
    pub_body = pub.json()
    assert pub_body["chunk_id"] == f"TEAMGAP-{case_id}"
    assert (root / pub_body["doc_path"]).exists()
    assert (root / pub_body["case_path"]).exists()

    # Check retrieval endpoint
    app.state.retriever = FakeRetriever(
        [{"chunk_id": f"TEAMGAP-{case_id}", "source_file": f"{case_id}.md", "title": "Approved", "text": "Hiện shop chưa kinh doanh lẻ màng RO model K100.", "score": 8.0}]
    )
    chk = client.post("/c5/regressions/check")
    assert chk.status_code == 200 and chk.json()["passed"] is True

    # Run answer_regression using injected fast fake turn & review pass
    async def fake_reg_turn(_q: str) -> dict:
        return {
            "answer": "Hiện shop chưa kinh doanh lẻ màng RO model K100 ạ.",
            "docs": [{"chunk_id": f"TEAMGAP-{case_id}", "text": "Hiện shop chưa kinh doanh lẻ màng RO model K100."}],
            "fallback": None,
            "model": "fake/test",
            "call_date": "2026-11-17",
        }

    app.state.regression_turn = fake_reg_turn
    obs = client.post(f"/c5/regressions/{case_id}/run")
    assert obs.status_code == 200
    obs_body = obs.json()
    assert obs_body["status"] == "pending_human_review"

    adjudicated = client.post(
        f"/c5/regressions/{case_id}/review",
        json={"observation_id": obs_body["observation_id"], "verdict": "pass", "rationale": "Truy hồi và trả lời đúng nguồn."},
    )
    assert adjudicated.status_code == 200 and adjudicated.json()["verdict"] == "pass"

    # Regression list reflects pass status & summary updates
    regs = client.get("/c5/regressions").json()["cases"]
    assert len(regs) == 1 and regs[0]["review"]["verdict"] == "pass"
    summary = client.get("/c5/summary").json()
    assert summary["gaps"]["published"] == 1 and summary["regressions"]["passed"] == 1
    assert summary["feedback"]["down"] == 1

    # Rounds endpoint returns ui_feedback even when eval/runs is empty in tmp_path
    rounds = client.get("/c5/rounds").json()
    assert rounds["rounds"] == [] and rounds["ui_feedback"]["down"] == 1


def test_qt06_privacy_delete_retires_ui_gaps_and_scrubs_call(c5_client, monkeypatch):
    from core.memory.consolidate import ConsolidateResult

    client, app, _ = c5_client
    started = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()
    sid = started["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns", json={"text": "Giá lõi K100 bao nhiêu?"}) as r:
        assert r.status_code == 200
        _ = list(r.iter_lines())

    fb = client.post(
        f"/calls/{sid}/turns/1/feedback",
        json={"vote": "down", "reason": "thieu_kien_thuc", "create_gap": True},
    )
    assert fb.status_code == 200
    case_id = fb.json()["proposed_case_id"]

    async def fake_end_call(_sid: str) -> ConsolidateResult:
        return ConsolidateResult(deleted=True, outcome="khac", summary_ok=True)

    monkeypatch.setattr(app.state.agent, "end_call", fake_end_call)
    ended = client.post(f"/calls/{sid}/end").json()
    assert ended["deleted"] is True and ended["c5"]["status"] == "restricted"

    # Candidate must be removed & retired, and proposing again from the deleted call must fail with 409
    cands = client.get("/c5/candidates").json()["candidates"]
    assert all(c["id"] != case_id for c in cands)
    re_propose = client.post("/c5/propose", json={"session_id": sid, "turn": 1, "question": "Câu hỏi khác"})
    assert re_propose.status_code == 409
    call_detail = client.get(f"/calls/{sid}").json()
    assert call_detail["turns"] == [] and call_detail["brief"] == {}


def test_c5_scope_filters_legacy_noise_and_keeps_actionable(c5_client):
    from core.backoffice.improve import CallIdentity
    from core.backoffice.improve.pipeline import _digest

    client, app, _ = c5_client
    store = app.state.c5_store

    async def seed() -> dict[str, str]:
        ids: dict[str, str] = {}
        specs = [
            ("act", "dev-c5-20261116", "Chưa có giá thay màng RO 10 lõi?", "unknown", None, "agent_uncertainty"),
            ("tv1", "test-v1-round0", "Câu từ test_v1 cũ?", "unknown", None, "agent_uncertainty"),
            ("ans", "dev-c5-20261116", "Câu đã trả lời lượt sau?", "answered", None, "consolidate_case"),
            ("fbk", "dev-c5-20261116", "Lỗi kỹ thuật fallback?", "unknown", None, "agent_fallback"),
            ("blk", "dev-c5-20261116", "", "unknown", "closing_cue", "agent_uncertainty"),
        ]
        async with store.connection() as conn, conn.transaction():
            for idx, (tag, run_id, q, q_stat, missing, src_type) in enumerate(specs):
                ident = CallIdentity("eval", "exec", "cfg", f"sc-{tag}", f"call_{idx}", f"sess-{tag}", run_id=run_id)
                call_ref = _digest(ident.__dict__)
                scen_ref = _digest([ident.source, ident.execution_id, ident.config, ident.scenario])
                sess_ref = _digest(ident.__dict__)
                cid = str(990000000000000000000000000000 + idx).zfill(30)
                ids[tag] = cid
                await conn.execute(
                    "INSERT INTO c5_calls (call_ref, revision, source, execution_id, config, scenario, call, session, run_id, status) "
                    "VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, 'completed')",
                    (call_ref, ident.source, ident.execution_id, ident.config, ident.scenario, ident.call, ident.session, run_id),
                )
                await conn.execute(
                    "INSERT INTO c5_revisions (call_ref, revision, status) VALUES (%s, 1, 'completed')",
                    (call_ref,),
                )
                await conn.execute(
                    "INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                    (cid, scen_ref, sess_ref, q),
                )
                await conn.execute(
                    "INSERT INTO c5_candidates (id, call_ref, revision, question_status, question_missing_reason) "
                    "VALUES (%s, %s, 1, %s, %s)",
                    (cid, call_ref, q_stat, missing),
                )
                await conn.execute(
                    "INSERT INTO c5_occurrences (candidate_id, source_id, source_type, turn, question_status) "
                    "VALUES (%s, %s, %s, 1, %s)",
                    (cid, f"{src_type}:{idx}", src_type, q_stat),
                )
        return ids

    seeded = client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())
    act_cands = client.get("/c5/candidates").json()["candidates"]
    act_ids = {c["id"] for c in act_cands}
    assert seeded["act"] in act_ids
    for hidden in ("tv1", "ans", "fbk", "blk"):
        assert seeded[hidden] not in act_ids

    all_cands = client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]
    all_ids = {c["id"] for c in all_cands}
    assert set(seeded.values()) <= all_ids

    s_act = client.get("/c5/summary").json()
    s_all = client.get("/c5/summary", params={"scope": "all"}).json()
    assert s_act["gaps"]["pending"] == 1 and s_all["gaps"]["pending"] == 5


def test_c5_candidate_context_ui_eval_and_qt06(c5_client):
    from core.backoffice.improve import CallIdentity
    from core.backoffice.improve.pipeline import _digest

    client, app, root = c5_client
    store = app.state.c5_store

    # 1. Eval run context (with >240 chars agent reply, tool call, outcome, and raw PII masked)
    ident = CallIdentity("c4", "exec-ctx", "full", "J999", "call_1", "sess-eval-ctx", run_id="dev-ctx-run")
    call_ref = _digest(ident.__dict__)
    scen_ref = _digest([ident.source, ident.execution_id, ident.config, ident.scenario])
    sess_ref = _digest(ident.__dict__)
    eval_cid = str(880000000000000000000000000001).zfill(30)

    r_ident = CallIdentity("c4", "exec-rest", "full", "J998", "call_1", "sess-rest-ctx", run_id="dev-ctx-run")
    r_call_ref = _digest(r_ident.__dict__)
    r_cid = str(880000000000000000000000000002).zfill(30)

    run_dir = root / "eval" / "runs" / "2026-11-17-dev-ctx"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "handoff.json").write_text(
        json.dumps(
            {
                "run_id": "dev-ctx-run",
                "execution_id": "exec-ctx",
                "calls": [{"scenario_id": "J999", "call": "call_1", "call_ref": call_ref, "outcome": "tu_choi"}],
            }
        ),
        encoding="utf-8",
    )
    long_reply = "Dạ phần chi tiết bảo hành phụ kiện này " + ("rất dài " * 40) + "SĐT 0984726714 ạ."
    (run_dir / "full.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "scenario_id": "J999",
                        "call": "call_1",
                        "turn": 1,
                        "customer_text": "Shop có bán lòng nồi lẻ không? Số mình 0984726714.",
                        "agent_text": "Để em tra catalog nhé.",
                        "_route": "hoi_san_pham",
                        "_intent": "hoi_san_pham",
                        "_brief": {"blockers": ["chưa chốt"]},
                        "tool_calls": [
                            {"name": "catalog.search", "args": {"query": "lòng nồi lẻ"}, "result": {"items": [], "total": 0}}
                        ],
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "scenario_id": "J999",
                        "call": "call_1",
                        "turn": 2,
                        "customer_text": "Sao lâu vậy em?",
                        "agent_text": long_reply,
                        "_route": "khac",
                        "_intent": "khac",
                        "_fallback": None,
                        "tool_calls": [],
                    },
                    ensure_ascii=False,
                ),
            ]
        ),
        encoding="utf-8",
    )

    async def seed_eval() -> None:
        async with store.connection() as conn, conn.transaction():
            for cref, sc, sess, status, cid in [
                (call_ref, ident, "sess-eval-ctx", "completed", eval_cid),
                (r_call_ref, r_ident, "sess-rest-ctx", "restricted", r_cid),
            ]:
                await conn.execute(
                    "INSERT INTO c5_calls (call_ref, revision, source, execution_id, config, scenario, call, session, run_id, status) "
                    "VALUES (%s, 1, %s, %s, %s, %s, %s, %s, %s, %s)",
                    (cref, sc.source, sc.execution_id, sc.config, sc.scenario, sc.call, sess, sc.run_id, status),
                )
                await conn.execute("INSERT INTO c5_revisions (call_ref, revision, status) VALUES (%s, 1, %s)", (cref, status))
                await conn.execute(
                    "INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                    (cid, scen_ref, sess_ref, "Shop có bán lòng nồi lẻ không?"),
                )
                await conn.execute(
                    "INSERT INTO c5_candidates (id, call_ref, revision, question_status) VALUES (%s, %s, 1, 'unknown')",
                    (cid, cref),
                )
                await conn.execute(
                    "INSERT INTO c5_occurrences (candidate_id, source_id, source_type, turn, question_status) "
                    "VALUES (%s, 'agent_uncertainty:2', 'agent_uncertainty', 2, 'unknown')",
                    (cid,),
                )

    client.portal.call(seed_eval) if hasattr(client, "portal") else asyncio.run(seed_eval())

    ctx_eval = client.get(f"/c5/candidates/{eval_cid}/context")
    assert ctx_eval.status_code == 200
    body = ctx_eval.json()
    assert body["available"] is True and body["source_kind"] == "eval" and body["outcome"] == "tu_choi"
    assert body["run_dir"] == "2026-11-17-dev-ctx" and body["highlight_turns"] == [2]
    assert len(body["turns"]) == 2
    assert body["turns"][0]["tool_calls"][0]["status"] == "empty"
    assert "0 kết quả" in body["turns"][0]["tool_calls"][0]["summary"]
    assert "0984726714" not in body["turns"][0]["customer_text"]
    assert len(body["turns"][1]["agent_text"]) > 250 and "0984726714" not in body["turns"][1]["agent_text"]

    # 2. Restricted QT-06 call never exposes turns
    ctx_rest = client.get(f"/c5/candidates/{r_cid}/context")
    assert ctx_rest.status_code == 200
    rbody = ctx_rest.json()
    assert rbody["available"] is False and rbody["reason"] == "restricted" and rbody["turns"] == []

    # 3. Live UI call + manual UIGAP proposal resolves session context + feedback highlight_turns
    started = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()
    sid = started["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns", json={"text": "Giá màng lọc RO K100 bao nhiêu?"}) as r:
        assert r.status_code == 200
        _ = list(r.iter_lines())
    fb = client.post(
        f"/calls/{sid}/turns/1/feedback",
        json={"vote": "down", "reason": "thieu_kien_thuc", "create_gap": True},
    ).json()
    ui_cid = fb["proposed_case_id"]
    ctx_ui = client.get(f"/c5/candidates/{ui_cid}/context")
    assert ctx_ui.status_code == 200
    ubody = ctx_ui.json()
    assert ubody["available"] is True and ubody["source_kind"] == "ui" and ubody["highlight_turns"] == [1]
    assert ubody["turns"][0]["feedback"]["vote"] == "down"


def test_knowledge_gap_filter_includes_handoff_without_requiring_publish_source(c5_client):
    client, _app, _root = c5_client
    started = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()
    sid = started["session_id"]
    with client.stream("POST", f"/calls/{sid}/turns", json={"text": "Bé sơ sinh dị ứng dùng máy này được không?"}) as r:
        assert r.status_code == 200
        _ = list(r.iter_lines())
    fb = client.post(
        f"/calls/{sid}/turns/1/feedback",
        json={"vote": "down", "reason": "thieu_kien_thuc", "create_gap": True},
    ).json()
    handoff_id = fb["proposed_case_id"]
    client.post(f"/calls/{sid}/end")

    # Reviewing the handoff sub-mode inside Thiếu thông tin succeeds without fake answer/source
    rev = client.post(
        f"/c5/candidates/{handoff_id}/review",
        json={"category": "handoff", "rationale": "Thiếu thông tin y tế, cần chuyển nhân viên chuyên môn."},
    )
    assert rev.status_code == 200 and rev.json()["category"] == "handoff"

    # Filtering by knowledge_gap includes both knowledge_gap and handoff rows
    filtered = client.get("/c5/candidates?category=knowledge_gap").json()["candidates"]
    assert any(c["id"] == handoff_id and c["category"] == "handoff" for c in filtered)

