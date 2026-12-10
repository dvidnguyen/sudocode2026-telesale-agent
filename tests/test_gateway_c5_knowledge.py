"""One-field knowledge flow (`/c5/knowledge`): add, edit, remove. Uses a temp root, so no search index is rebuilt."""
import asyncio
import json

import pytest

from gateway import c5_knowledge_routes
from tests.test_c5_knowledge_check import agent, grade
from tests.test_gateway_c5 import c5_client  # noqa: F401  (fixture)

CID = "UIGAPknowledge0000000000000001"


@pytest.fixture(autouse=True)
def search_store(monkeypatch):
    """Stands in for the Qdrant lookup: chunk id -> indexed text. None = unreachable."""
    store = {"texts": {}}
    monkeypatch.setattr(c5_knowledge_routes, "indexed_texts",
                        lambda ids: None if store["texts"] is None
                        else {i: store["texts"][i] for i in ids if i in store["texts"]})
    return store


def test_the_listing_says_what_the_search_store_really_holds(c5_client, search_store):  # noqa: F811
    client, _, root = c5_client
    folder = root / "knowledge" / "approved"
    folder.mkdir(parents=True)
    for cid in ("1", "2", "3"):
        (folder / f"{cid}.md").write_text(f"Nguồn: x\n\n## [TEAMGAP-{cid}] t\nNội dung {cid}\n", encoding="utf-8")
    search_store["texts"] = {"TEAMGAP-1": "Nội dung 1", "TEAMGAP-2": "Bản cũ"}
    listed = client.get("/c5/knowledge").json()
    assert {x["case_id"]: x["index_state"] for x in listed["items"]} == {"1": "indexed", "2": "outdated", "3": "missing"}
    assert listed["items"][0]["doc_path"].startswith("knowledge/approved/") and listed["collection"]
    search_store["texts"] = None
    assert {x["index_state"] for x in client.get("/c5/knowledge").json()["items"]} == {"unknown"}


def test_a_health_question_is_published_only_as_a_confirmed_fact(c5_client):  # noqa: F811
    client, app, root = c5_client
    store = app.state.c5_store
    cid = "UIGAPhealth000000000000000001"

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                               (cid, "a" * 64, "b" * 64, "Chị bị hen suyễn dùng máy lọc được không?"))

    client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())
    doc = root / "knowledge" / "approved" / f"{cid}.md"
    body = {"answer": "Máy dùng màng lọc HEPA H13.", "source": "Tài liệu hãng"}
    refused = client.post(f"/c5/knowledge/{cid}", json=body)
    assert refused.status_code == 400 and refused.json()["detail"]["code"] == "needs_official_fact", refused.text
    assert not doc.exists()
    assert client.post(f"/c5/knowledge/{cid}", json={**body, "official_fact": True}).status_code == 200
    assert client.put(f"/c5/knowledge/{cid}", json=body).status_code == 400  # editing needs it again
    [item] = client.get("/c5/knowledge").json()["items"]
    assert item["needs_official_fact"] is True


def test_a_thumbs_down_question_carries_how_its_call_ended(c5_client):  # noqa: F811
    client, app, _ = c5_client
    session = "thumbs-session"
    app.state.calls[session] = {"session_id": session, "turns": [{"turn": 1, "customer_text": "Có gói quà không?"}],
                                "result": {"outcome": "tu_choi"}}
    down = client.post(f"/calls/{session}/turns/1/feedback",
                       json={"vote": "down", "reason": "thieu_kien_thuc", "create_gap": True,
                             "question": "Shop có gói quà không?"})
    assert down.status_code == 200, down.text
    case_id = down.json()["proposed_case_id"]
    [row] = [c for c in client.get("/c5/candidates").json()["candidates"] if c["id"] == case_id]
    assert (row["origin"], row["call_outcome"], row["group"]["priority"]) == ("ui_proposal", "tu_choi", "P1")
    assert row["group"]["reasons"] == ["có cuộc gọi kết thúc: khách từ chối"]


def test_a_thumbs_down_on_a_question_already_recorded_makes_no_second_line(c5_client):  # noqa: F811
    from core.backoffice.improve import CallIdentity
    from core.backoffice.improve.pipeline import _digest

    client, app, _ = c5_client
    store, session, cid = app.state.c5_store, "ui-thumbs-dup", str(550000000000000000000000000001).zfill(30)
    ident = CallIdentity("ui", "gateway", "cfg", f"ui:{session}", "call_1", session, run_id="ui-live")
    ref = _digest(ident.__dict__)
    said = "Shop có lắp đặt tại nhà không em?"

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute(
                "INSERT INTO c5_calls (call_ref, revision, source, execution_id, config, scenario, call, session, "
                "run_id, status) VALUES (%s, 1, 'ui', 'gateway', 'cfg', %s, 'call_1', %s, 'ui-live', 'completed')",
                (ref, ident.scenario, session))
            await conn.execute("INSERT INTO c5_revisions (call_ref, revision, status) VALUES (%s, 1, 'completed')",
                               (ref,))
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s,%s,%s,%s)",
                               (cid, "a" * 64, "b" * 64, "Shop có nhận lắp đặt tại nhà không?"))
            await conn.execute("INSERT INTO c5_candidates (id, call_ref, revision, question_status) "
                               "VALUES (%s, %s, 1, 'unresolved')", (cid, ref))
            await conn.execute("INSERT INTO c5_occurrences (candidate_id, source_id, source_type, turn, "
                               "question_status) VALUES (%s, 'consolidate_case:0', 'consolidate_case', 1, 'unresolved')",
                               (cid,))

    client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())
    app.state.calls[session] = {"session_id": session, "turns": [{"turn": 1, "customer_text": said}],
                                "result": {"outcome": "khac"}}
    down = client.post(f"/calls/{session}/turns/1/feedback",
                       json={"vote": "down", "reason": "thieu_kien_thuc", "create_gap": True, "question": said})
    assert down.status_code == 200, down.text
    shown = {c["id"]: c for c in client.get("/c5/candidates").json()["candidates"]}
    assert cid in shown and down.json()["proposed_case_id"] not in shown
    assert shown[cid]["group"]["staff_reported"] is True


def test_the_rules_page_also_lists_the_checks_written_in_code(c5_client):  # noqa: F811
    client, _, _ = c5_client
    rules = client.get("/c5/rules").json()
    assert {"CODE-INTERNAL", "CODE-QUOTE", "CODE-HEALTH"} <= {r["id"] for r in rules["code_rules"]}
    assert {a["id"] for a in rules["actions"]} >= {"add_doc", "specialist", "system_data", "fix_agent", "known"}


def test_add_edit_and_remove_knowledge(c5_client):  # noqa: F811
    client, app, root = c5_client
    store = app.state.c5_store

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                               (CID, "a" * 64, "b" * 64, "Shop có bán máy giặt không?"))

    client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())
    doc = root / "knowledge" / "approved" / f"{CID}.md"

    assert client.post(f"/c5/knowledge/{CID}", json={"answer": "Gọi 0901234567 nhé", "source": "Quản lý"}).status_code == 400
    assert not doc.exists()

    # Nothing is published without saying what confirms it.
    assert client.post(f"/c5/knowledge/{CID}", json={"answer": "Shop không bán máy giặt."}).status_code == 422
    assert not doc.exists()

    blocked = client.post(f"/c5/knowledge/{CID}", json={"answer": "Giá nhập là 3 triệu.", "source": "Quản lý"})
    assert blocked.status_code == 400 and blocked.json()["detail"]["code"] == "not_publishable", blocked.text
    assert not doc.exists()

    added = client.post(f"/c5/knowledge/{CID}",
                        json={"answer": "Shop không bán máy giặt.", "source": "Quản lý ngành hàng\nxác nhận"})
    assert added.status_code == 200, added.text
    assert "Shop không bán máy giặt." in doc.read_text(encoding="utf-8")
    # A temp root is never indexed, and the reply says so instead of claiming success.
    assert (added.json()["doc_path"], added.json()["chunk_id"], added.json()["index_state"]) == (
        f"knowledge/approved/{CID}.md", f"TEAMGAP-{CID}", "missing")
    assert client.post(f"/c5/knowledge/{CID}", json={"answer": "Lần nữa.", "source": "Quản lý"}).status_code == 409
    [item] = client.get("/c5/knowledge").json()["items"]
    assert (item["question"], item["editable"]) == ("Shop có bán máy giặt không?", True)
    assert item["source"] == "Quản lý ngành hàng xác nhận"

    assert client.put(f"/c5/knowledge/{CID}", json={"answer": "Shop sắp bán máy giặt.", "source": "Quản lý"}).status_code == 200
    assert client.get("/c5/knowledge").json()["items"][0]["answer"] == "Shop sắp bán máy giặt."
    leak = client.put(f"/c5/knowledge/{CID}", json={"answer": "Giá sàn là 90%.", "source": "Quản lý"})
    assert leak.status_code == 400 and "Giá sàn" not in doc.read_text(encoding="utf-8")

    assert client.delete(f"/c5/knowledge/{CID}").status_code == 200
    assert not doc.exists() and client.get("/c5/knowledge").json()["items"] == []
    assert not (root / "eval" / "testsets" / "knowledge_regression" / f"{CID}.json").exists()
    # The question is waiting again: it can be answered a second time.
    listed = {c["id"]: c for c in client.get("/c5/candidates", params={"scope": "all"}).json()["candidates"]}
    assert (listed[CID]["approved"], listed[CID]["category"]) == (False, None)
    again = client.post(f"/c5/knowledge/{CID}", json={"answer": "Shop không bán máy giặt.", "source": "Quản lý"})
    assert again.status_code == 200 and doc.exists(), again.text
    assert client.post(f"/c5/candidates/{CID}/reopen").status_code == 409  # remove the document first


def test_a_decision_can_be_taken_back(c5_client):  # noqa: F811
    client, app, _ = c5_client
    store = app.state.c5_store
    cid = "UIGAPreopen000000000000000001"

    async def seed() -> None:
        async with store.connection() as conn, conn.transaction():
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                               (cid, "a" * 64, "b" * 64, "Shop có gói quà không?"))

    client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())
    assert client.post(f"/c5/candidates/{cid}/reopen").status_code == 409  # nothing to take back yet
    done = client.post(f"/c5/candidates/{cid}/review", json={"category": "unclear", "rationale": "bấm nhầm"})
    assert done.status_code == 200
    assert client.post(f"/c5/candidates/{cid}/reopen").status_code == 200
    [item] = [c for c in client.get("/c5/candidates").json()["candidates"] if c["id"] == cid]
    assert (item["approved"], item["rationale"]) == (False, None)


def test_a_committed_document_without_a_case_here_cannot_be_changed(c5_client):  # noqa: F811
    client, _, root = c5_client
    doc = root / "knowledge" / "approved" / "123.md"
    doc.parent.mkdir(parents=True)
    doc.write_text("Nguồn: x\n\n## [TEAMGAP-123] Câu hỏi đã duyệt\nNội dung của nhóm\n", encoding="utf-8")
    assert client.get("/c5/knowledge").json()["items"][0]["editable"] is False
    assert client.put("/c5/knowledge/123", json={"answer": "đổi", "source": "Quản lý"}).status_code == 409
    assert client.delete("/c5/knowledge/123").status_code == 409 and doc.exists()

def test_endpoint_stores_the_result_and_marks_it_stale_after_an_edit(c5_client):  # noqa: F811
    client, app, root = c5_client
    doc = root / "knowledge" / "approved" / "1.md"
    case = root / "eval" / "testsets" / "knowledge_regression" / "1.json"
    doc.parent.mkdir(parents=True)
    case.parent.mkdir(parents=True)
    write = lambda text: doc.write_text(f"Nguồn: x\n\n## [TEAMGAP-1] t\n{text}\n", encoding="utf-8")  # noqa: E731
    write("Shop không bán máy giặt.")
    case.write_text(json.dumps({"case_id": "1", "question": "Có bán máy giặt không?",
                                "expected_chunk_id": "TEAMGAP-1"}), encoding="utf-8")
    app.state.regression_turn, app.state.knowledge_check_model = agent(), grade()

    done = client.post("/c5/knowledge/1/test")
    assert done.status_code == 200 and done.json()["status"] == "pass", done.text
    [item] = client.get("/c5/knowledge").json()["items"]
    assert (item["test"]["status"], item["test"]["stale"]) == ("pass", False)
    write("Shop sắp bán máy giặt.")
    assert client.get("/c5/knowledge").json()["items"][0]["test"]["stale"] is True
    assert client.post("/c5/knowledge/999/test").status_code == 404


def test_replay_uses_the_recorded_question_and_only_its_prior_dialogue(c5_client, monkeypatch):  # noqa: F811
    from tests.test_knowledge_replay import original

    client, app, root = c5_client
    folder = root / "knowledge" / "approved"
    folder.mkdir(parents=True)
    (folder / "1.md").write_text("Nguồn: demo\n\n## [TEAMGAP-1] t\nDải nhiệt 35–45°C.\n", encoding="utf-8")
    cases = root / "eval" / "testsets" / "knowledge_regression"
    cases.mkdir(parents=True)
    (cases / "1.json").write_text(json.dumps({'case_id': '1', 'question': 'Câu tổng hợp',
                                             'expected_chunk_id': 'TEAMGAP-1'}), encoding='utf-8')
    captured = []

    async def context(case_id, request):
        return original()

    async def rerun(request, question, **kwargs):
        captured.append((question, kwargs))
        return {'answer': 'Dải nhiệt 35–45°C.', 'docs': [{'chunk_id': 'TEAMGAP-1'}], 'model': 'fake'}

    monkeypatch.setattr(c5_knowledge_routes, 'candidate_context', context)
    monkeypatch.setattr(c5_knowledge_routes, '_gateway_regression_turn', rerun)
    app.state.knowledge_check_model = grade()
    preview = client.get('/c5/knowledge/1/comparison').json()
    assert preview['replay']['before']['turn'] == 2
    response = client.post('/c5/knowledge/1/test', json={'turn': 2})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['question'] == original()['turns'][1]['customer_text']
    assert result['comparison']['fingerprint'] == preview['replay']['fingerprint']
    assert result['changed'] is True and result['status'] == 'pass'
    assert captured[0][1]['history'] == preview['replay']['history']
    stored = client.get('/c5/knowledge').json()['items'][0]['test']
    assert stored['comparison']['before']['answer'] == 'Chưa có tài liệu.'
    assert client.post('/c5/knowledge/1/test', json={'turn': 99}).status_code == 400

    async def restricted(case_id, request):
        return {'available': False, 'reason': 'restricted', 'source_kind': 'restricted'}

    monkeypatch.setattr(c5_knowledge_routes, 'candidate_context', restricted)
    assert client.get('/c5/knowledge/1/comparison').json()['replay'] is None
    assert client.post('/c5/knowledge/1/test').status_code == 409
    assert len(captured) == 1


def _seed_gap(client, app, cid: str, question: str) -> None:
    async def seed() -> None:
        async with app.state.c5_store.connection() as conn, conn.transaction():
            await conn.execute("INSERT INTO gaps (id, scenario_ref, session_ref, question) VALUES (%s, %s, %s, %s)",
                               (cid, "a" * 64, "b" * 64, question))

    client.portal.call(seed) if hasattr(client, "portal") else asyncio.run(seed())


def test_the_candidate_review_path_has_the_same_health_gate(c5_client):  # noqa: F811
    client, app, root = c5_client
    cid = "UIGAPhealth000000000000000002"
    _seed_gap(client, app, cid, "Chị bị hen suyễn dùng máy lọc được không?")
    body = {"category": "knowledge_gap", "rationale": "Thiếu", "answer": "Máy dùng màng lọc HEPA H13.",
            "source": "Tài liệu hãng"}
    refused = client.post(f"/c5/candidates/{cid}/review", json=body)
    assert refused.status_code == 400 and refused.json()["detail"]["code"] == "needs_official_fact", refused.text
    assert client.post(f"/c5/candidates/{cid}/review", json={**body, "official_fact": True}).status_code == 200
    assert client.post(f"/c5/candidates/{cid}/publish").status_code == 200  # the confirmation was recorded
    assert (root / "knowledge" / "approved" / f"{cid}.md").exists()


def test_approvals_need_a_logged_in_supervisor_by_default(c5_client, monkeypatch):  # noqa: F811
    client, app, _ = c5_client
    monkeypatch.setenv("C5_REVIEW_LOGIN", "true")
    cid = "UIGAPlogin0000000000000000001"
    _seed_gap(client, app, cid, "Shop có gói quà không?")
    answer = {"answer": "Có gói quà giấy kraft.", "source": "Nhóm quy định cho bản demo"}
    refused = client.post(f"/c5/knowledge/{cid}", json=answer)
    assert refused.status_code == 401 and refused.json()["detail"]["code"] == "login_required", refused.text
    assert client.post(f"/c5/candidates/{cid}/review",
                       json={"category": "unclear", "rationale": "x"}).status_code == 401
    assert client.get("/c5/knowledge").status_code == 200  # reading stays open


def test_a_conflicting_answer_waits_for_the_reviewer_to_confirm(c5_client, monkeypatch):  # noqa: F811
    client, app, root = c5_client
    monkeypatch.setenv("C5_CONFLICT_CHECK", "true")
    cid = "UIGAPconflict00000000000000001"
    _seed_gap(client, app, cid, "Quà GIFT-FILTER hết thì được voucher không?")

    class Model:
        async def ainvoke(self, _messages):
            return type("Out", (), {"text": json.dumps({"findings": [{
                "chunk_id": "KM-07", "relation": "conflict", "reason": "Tài liệu có cơ chế voucher",
                "quote": "nếu quà hết, thay bằng voucher giá trị tương đương"}]})})()

    app.state.conflict_model = Model()
    monkeypatch.setattr("gateway.c5_routes.load_chunks", type("L", (), {"__wrapped__": staticmethod(lambda: [
        {"chunk_id": "KM-07", "source_file": "dieu-khoan-khuyen-mai.md", "title": "Quà tặng kèm",
         "text": "Quà tặng chỉ tặng khi còn hàng; nếu quà hết, thay bằng voucher giá trị tương đương."}])})())
    body = {"answer": "Shop chưa có thông tin về voucher thay quà.", "source": "Nhóm quy định cho bản demo"}
    refused = client.post(f"/c5/knowledge/{cid}", json=body)
    detail = refused.json()["detail"]
    assert refused.status_code == 409 and detail["code"] == "knowledge_conflict", refused.text
    assert "KM-07" in detail["message"] and detail["findings"][0]["relation"] == "conflict"
    assert not (root / "knowledge" / "approved" / f"{cid}.md").exists()
    assert client.post(f"/c5/knowledge/{cid}", json={**body, "conflicts_ack": True}).status_code == 200
