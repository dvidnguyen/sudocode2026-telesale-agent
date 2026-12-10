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
    monkeypatch.setenv("C5_GAP_JUDGE", "false")  # no extra model call at end_call; the judge test calls the API itself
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


def test_c5_rules_editor_trials_drafts_and_saves_a_new_revision(c5_client, monkeypatch, tmp_path):
    from core.backoffice.improve import raise_rules

    client, app, _ = c5_client
    original = raise_rules.load_rules()
    path = tmp_path / "raise-rules.json"
    raise_rules.write_rules(original, path)
    monkeypatch.setattr(raise_rules, "RULES_FILE", path)

    current = client.get("/c5/rules").json()
    assert current["can_edit"] is True
    case = current["cases"][0]
    topic = next(t for t in current["topics"] if t["id"] == "product")
    edit = {
        "base_version": current["version"],
        "cases": [{"id": case["id"], "title": "Thông số sản phẩm còn thiếu",
                   "example": case["example"], "guidance": "Use the updated product specification rule."}],
        "topics": [{"id": topic["id"], "label": "Thông số và sản phẩm", "guidance": topic["guidance"],
                    "raise_guidance": "Ghi nhận phần thông số còn thiếu.",
                    "skip_guidance": "Bỏ qua thông số đã có trong catalog.", "example": "Bình này có dung tích bao nhiêu?"}],
        "topic_guidance": [*current["topic_guidance"], "Use the shop data to identify the missing fact."],
    }
    verdict = {"id": "sample", "understandable": True, "about_shop": True, "needs_customer_detail": False,
               "needs_person": False, "answered_in_call": False, "missing": "Dung tích", "data_source": None,
               "rule": case["id"], "topic": topic["id"], "reason": "Tài liệu chưa có dung tích."}

    class RuleModel:
        def __init__(self):
            self.prompt = ""

        async def ainvoke(self, messages):
            self.prompt = messages[0].content
            return AIMessage(json.dumps({"results": [verdict]}))

    model = RuleModel()
    app.state.gap_judge_model = model
    before = client.get("/c5/candidates").json()
    attempt = client.post("/c5/rules/trial", json={"question": "Bình này có dung tích bao nhiêu?", "draft": edit})
    assert attempt.status_code == 200
    result = attempt.json()
    assert (result["raise"], result["rule_id"], result["topic"]) == (True, case["id"], topic["id"])
    assert result["rule_title"] == edit["cases"][0]["title"]
    assert edit["cases"][0]["guidance"] in model.prompt
    assert edit['topics'][0]['raise_guidance'] in model.prompt
    assert edit['topics'][0]['skip_guidance'] in model.prompt
    assert raise_rules.load_rules() == original
    assert client.get("/c5/candidates").json() == before

    invalid = {**edit, "topics": [{**edit["topics"][0], "id": "unknown"}]}
    assert client.put("/c5/rules", json=invalid).status_code == 422
    assert raise_rules.load_rules() == original

    saved = client.put("/c5/rules", json=edit)
    assert saved.status_code == 200 and saved.json()["version"] == current["version"] + 1
    assert saved.json()["cases"][0]["action"] == case["action"]
    assert saved.json()["topics"][0]["legacy_rules"] == original["topics"][0]["legacy_rules"]
    assert saved.json()['topics'][0]['raise_guidance'] == edit['topics'][0]['raise_guidance']
    assert saved.json()['topics'][0]['example'] == edit['topics'][0]['example']
    assert client.get("/c5/rules").json() == saved.json()
    assert client.put("/c5/rules", json=edit).status_code == 409

    repeat = client.put("/c5/rules", json={**edit, "base_version": saved.json()["version"]})
    assert repeat.status_code == 200 and repeat.json()["version"] == saved.json()["version"]
    internal = client.post("/c5/rules/trial", json={"question": "Giá nhập máy này bao nhiêu?"}).json()
    assert (internal["raise"], internal["rule_id"]) == (False, "CODE-INTERNAL")

    class ModelAuthError(Exception):
        status_code = 401

    async def unauthorized(_messages):
        raise ModelAuthError

    monkeypatch.setattr(model, "ainvoke", unauthorized)
    unavailable = client.post("/c5/rules/trial", json={"question": "Bình này có dung tích bao nhiêu?"})
    assert unavailable.status_code == 502 and unavailable.json()["detail"]["code"] == "rules_model_auth"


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
            "topic": "price",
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

    # The 👎 and the automatic ABSTAIN candidate are the same turn: one queue line, marked as also reported by staff.
    # The 👎 case stays stored and reviewable.
    cands = client.get("/c5/candidates").json()["candidates"]
    assert case_id not in {c["id"] for c in cands}
    assert [(c["group"]["staff_reported"], c["topic"]) for c in cands] == [(True, "price")]
    by_id = {c["id"]: c for c in client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]}
    assert by_id[case_id]["queue_exclusion"]["code"] == "merged" and by_id[case_id]["approved"] is False
    assert by_id[case_id]["topic"] == "price"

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
    status = rounds["status"]  # where C.5 stands: one published document, nothing measured yet
    assert status["loop"] == {"documents": 1, "regression_cases": 1} and status["feedback"]["thumbs"] == 1
    assert status["review"]["decisions"] >= 1 and status["gap_measurement"] is None and rounds["comparison"] is None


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

    # A reply that only says the agent did not catch the customer leaves the queue, stays listed under "all".
    async def mishear() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute("UPDATE c5_occurrences SET evidence='Dạ em nghe chưa rõ ạ' WHERE candidate_id=%s",
                               (seeded["act"],))

    client.portal.call(mishear) if hasattr(client, "portal") else asyncio.run(mishear())
    assert seeded["act"] not in {c["id"] for c in client.get("/c5/candidates").json()["candidates"]}
    listed = {c["id"]: c for c in client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]}
    assert listed[seeded["act"]]["queue_exclusion"]["code"] == "not_understood"
    filtered = client.get("/c5/summary").json()["gaps"]
    assert filtered["pending"] == 0 and filtered["excluded"] == {"not_understood": 1}
    assert client.get("/c5/summary", params={"scope": "all"}).json()["gaps"]["pending"] == 5


def test_c5_judge_moves_non_gaps_out_of_the_queue(c5_client):
    from core.backoffice.improve.pipeline import _digest
    from gateway.c5_routes import ui_call_identity

    client, app, _ = c5_client
    store = app.state.c5_store
    session = "ui-judge-session"
    cid = str(770000000000000000000000000001).zfill(30)
    ident = ui_call_identity(session, None)
    call_ref = _digest(ident.__dict__)

    def run(coro_fn):
        return client.portal.call(coro_fn) if hasattr(client, "portal") else asyncio.run(coro_fn())

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO c5_calls (call_ref, revision, source, execution_id, config, scenario, call, session, "
                "run_id, status) VALUES (%s, 1, 'ui', 'gateway', 'cfg', %s, 'call_1', %s, 'ui-live', 'completed')",
                (call_ref, ident.scenario, session))
            await conn.execute("INSERT INTO c5_revisions (call_ref, revision, status) VALUES (%s, 1, 'completed')",
                               (call_ref,))
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                               (cid, "a" * 64, "b" * 64, "Liệu 1 cái có đủ hay không"))
            await conn.execute("INSERT INTO c5_candidates (id, call_ref, revision, question_status) "
                               "VALUES (%s, %s, 1, 'unresolved')", (cid, call_ref))
            await conn.execute("INSERT INTO c5_occurrences (candidate_id, source_id, source_type, question_status) "
                               "VALUES (%s, 'consolidate:0', 'consolidate', 'unresolved')", (cid,))

    run(seed)
    app.state.calls[session] = {"turns": [{"turn": 1, "customer_text": "Sao có 1 cái thì đủ",
                                           "agent_text": "Dạ phòng mình bao nhiêu mét vuông ạ?"}]}
    queued = lambda: {c["id"] for c in client.get("/c5/candidates").json()["candidates"]}  # noqa: E731

    app.state.gap_judge_model = FakeToolModel(messages=iter([AIMessage("không phải JSON")]))
    failed = client.post("/c5/judge", json={}).json()
    assert (failed["model_calls"], failed["failed_calls"]) == (1, 1) and cid in queued()

    verdict = {"id": cid, "understandable": True, "about_shop": True, "needs_customer_detail": True,
               "needs_person": False, "answered_in_call": False, "missing": None, "data_source": None,
               "data_quote": None, "reason": "Không rõ cái nào."}
    app.state.gap_judge_model = FakeToolModel(messages=iter([AIMessage(json.dumps({"results": [verdict]}))]))
    done = client.post("/c5/judge", json={}).json()
    assert (done["model_calls"], done["judged"]) == (1, 1) and cid not in queued()
    listed = {c["id"]: c for c in client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]}
    assert listed[cid]["queue_exclusion"]["code"] == "ai_unclear" and "Không rõ cái nào" in listed[cid]["ai_judgement"]
    assert client.get("/c5/summary").json()["gaps"]["excluded"] == {"ai_unclear": 1}
    assert client.post("/c5/judge", json={}).json()["model_calls"] == 0  # a stored verdict is not paid for again

    # A new question found during the same call review stores the topic alongside its verdict.
    another = {**verdict, "id": None, "question": "Sản phẩm có màu xanh không?", "turn": 1,
               "needs_customer_detail": False, "rule": "R-ATTR", "topic": "product",
               "missing": "màu xanh", "customer_quote": "Sản phẩm có màu xanh không?"}
    app.state.calls[session]["turns"][0]["customer_text"] = "Sản phẩm có màu xanh không?"
    app.state.gap_judge_model = FakeToolModel(
        messages=iter([AIMessage(json.dumps({"results": [], "new_questions": [another]}))])
    )
    rescanned = client.post("/c5/judge", json={"redo": True})
    assert rescanned.status_code == 200 and rescanned.json()["judged"] == 1
    queued_candidates = client.get("/c5/candidates").json()["candidates"]
    assert any(c["ai_rule"] == "R-ATTR" and c["topic"] == "product" for c in queued_candidates)

    # A reviewer's decision wins over the AI's.
    reviewed = client.post(f"/c5/candidates/{cid}/review", json={"category": "unclear", "rationale": "đã xem"})
    assert reviewed.status_code == 200 and cid in queued()

    async def scrubbed() -> dict:
        await app.state.ui_store.scrub_call(session)
        return await app.state.ui_store.gap_verdicts()

    assert run(scrubbed) == {}  # QT-06


def test_c5_repeats_show_as_one_question_and_can_be_split(c5_client):
    from core.backoffice.improve import CallIdentity
    from core.backoffice.improve.pipeline import _digest

    client, app, _ = c5_client
    store = app.state.c5_store
    ids = [str(660000000000000000000000000000 + n).zfill(30) for n in (1, 2)]

    def run(coro_fn):
        return client.portal.call(coro_fn) if hasattr(client, "portal") else asyncio.run(coro_fn())

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            for n, cid in enumerate(ids):
                session = f"ui-repeat-{n}"
                ident = CallIdentity("ui", "gateway", "cfg", f"ui:{session}", "call_1", session, run_id="ui-live")
                ref = _digest(ident.__dict__)
                await conn.execute(
                    "INSERT INTO c5_calls (call_ref, revision, source, execution_id, config, scenario, call, session, "
                    "run_id, status) VALUES (%s, 1, 'ui', 'gateway', 'cfg', %s, 'call_1', %s, 'ui-live', 'completed')",
                    (ref, ident.scenario, session))
                await conn.execute("INSERT INTO c5_revisions (call_ref, revision, status) VALUES (%s, 1, 'completed')",
                                   (ref,))
                await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s,%s,%s,%s)",
                                   (cid, "a" * 64, "b" * 64, f"Shop có gói quà không, cách hỏi {n}?"))
                await conn.execute("INSERT INTO c5_candidates (id, call_ref, revision, question_status) "
                                   "VALUES (%s, %s, 1, 'unresolved')", (cid, ref))
        gap = {"verdict": "knowledge_gap", "reason": "thiếu", "source_ref": None, "tags": []}
        await app.state.ui_store.save_gap_verdicts("ui-repeat-0", {ids[0]: gap}, "fake")
        await app.state.ui_store.save_gap_verdicts("ui-repeat-1", {ids[1]: {**gap, "same_as": ids[0]}}, "fake")

    run(seed)
    queued = lambda: {c["id"]: c for c in client.get("/c5/candidates").json()["candidates"]}  # noqa: E731
    shown = queued()
    assert len(set(shown) & set(ids)) == 1
    [leader] = [c for i, c in shown.items() if i in ids]
    assert (leader["group"]["ask_count"], leader["group"]["priority"]) == (2, "P1")
    [member] = leader["group"]["members"]
    assert client.get("/c5/summary").json()["gaps"]["excluded"] == {"merged": 1}
    assert client.post(f"/c5/candidates/{member['id']}/split").status_code == 200
    shown = queued()
    assert set(ids) <= set(shown) and {shown[i]["group"]["priority"] for i in ids} == {"P2"}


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
    assert set(body["suggestion"]) == {"category", "handoff", "confidence", "reason", "check", "evidence"}

    # 2. Restricted QT-06 call never exposes turns
    ctx_rest = client.get(f"/c5/candidates/{r_cid}/context")
    assert ctx_rest.status_code == 200
    rbody = ctx_rest.json()
    assert rbody["available"] is False and rbody["reason"] == "restricted" and rbody["turns"] == []
    assert "suggestion" not in rbody  # QT-06: nothing is derived from a restricted call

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
    assert ubody["suggestion"]["category"] == "tool"  # a price question belongs to the price tool
    listed = client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]
    assert next(c for c in listed if c["id"] == ui_cid)["category"] is None  # a suggestion never classifies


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

