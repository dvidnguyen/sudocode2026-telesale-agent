"""Regression checks for lesson versioning, activation gates and runtime selection."""
import os
import time
from types import SimpleNamespace
from uuid import uuid4

import psycopg
from psycopg import sql
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.backoffice.improve.lesson_library import LessonLibrary, fingerprint
from core.agent.lessons import active_lessons, lessons_block
from langchain_core.messages import HumanMessage
from gateway import lesson_routes


@pytest.fixture
def client(monkeypatch):
    base = os.environ.get("LESSON_TEST_ADMIN_URI")
    if not base:
        pytest.skip("LESSON_TEST_ADMIN_URI is required to create an isolated test database")
    name = "lesson_test_" + uuid4().hex[:12]
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    monkeypatch.setenv("HARNESS_POSTGRES_URI", base.rsplit("/", 1)[0] + "/" + name)
    monkeypatch.setenv("HARNESS_LESSON_LIBRARY", "true")
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    library = LessonLibrary()
    library.initialize({"lessons": []})
    library.add([{"id": "L-test", "status": "proposed", "objection": "dat_qua",
                  "lesson": "Hỏi ngân sách và nhu cầu trước khi gợi ý mẫu khác phù hợp.",
                  "avoid": "", "quote": "Anh muốn tham khảo mẫu phù hợp ngân sách hơn không?",
                  "turn": 1, "call": "TEST-CALL", "reasons": [], "quality_version": 2}])
    monkeypatch.setattr(lesson_routes, "_initialized", True)
    app = FastAPI()
    app.include_router(lesson_routes.router)
    app.state.auth = None
    app.state.retriever = None
    app.state.runtime = SimpleNamespace(roles={name: SimpleNamespace(model="fixture", provider="fixture") for name in ("agent", "decider")})
    app.state.calls = {}
    with TestClient(app) as http:
        yield http
    with psycopg.connect(base, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def row(client):
    return client.get("/lessons").json()["lessons"][0]


def patch(client, status, **extra):
    return client.patch("/lessons/L-test", json={"status": status, "revision": row(client)["revision"],
                                              "reviewer": "Tester", **extra})


def accepted_trial(client):
    library = LessonLibrary()
    record = row(client)
    trial = {"mode": "agent_sandbox", "id": "trial", "version": record["version"], "fingerprint": fingerprint(record),
             "cases": [{"assessment": True, "observable_ok": True}], "model": "fixture"}
    library.mutate(record["id"], record["revision"], "test", "tester", lambda r: r["trials"].append(trial))


def test_approval_does_not_activate(client):
    assert patch(client, "approved").status_code == 200
    assert active_lessons() == []
    assert patch(client, "active").status_code == 409


def test_activation_is_refused_when_agent_lesson_loading_is_off(client, monkeypatch):
    assert patch(client, "approved").status_code == 200
    accepted_trial(client)
    monkeypatch.setenv("HARNESS_LESSON_LIBRARY", "false")
    result = patch(client, "active")
    assert result.status_code == 409
    assert row(client)["status"] == "approved" and not row(client).get("active_snapshot")


def test_legacy_proposal_cannot_be_approved(client):
    record = row(client)
    LessonLibrary().mutate(record["id"], record["revision"], "legacy", "tester",
                           lambda value: value.pop("quality_version", None))
    assert patch(client, "approved").status_code == 409


def test_conflicting_revision_is_rejected(client):
    initial = row(client)["revision"]
    assert patch(client, "approved").status_code == 200
    result = client.patch("/lessons/L-test", json={"status": "rejected", "revision": initial, "reviewer": "Other"})
    assert result.status_code == 409
    assert row(client)["status"] == "approved"


def test_activation_snapshot_survives_edit_then_retire(client):
    patch(client, "approved")
    accepted_trial(client)
    assert patch(client, "active").status_code == 200
    before = active_lessons()[0]["lesson"]
    assert "L-test v1" in lessons_block([HumanMessage("Giá cao quá")])
    result = patch(client, "edit", lesson="Làm rõ nhu cầu chính rồi hỏi ngân sách phù hợp trước khi giới thiệu mẫu.", objection="dat_qua")
    assert result.status_code == 200
    assert row(client)["version"] == 2
    assert active_lessons()[0]["lesson"] == before
    assert patch(client, "approved").status_code == 200  # a human edit can be retried, but needs a fresh trial
    assert patch(client, "active").status_code == 409
    assert patch(client, "retired").status_code == 200
    assert active_lessons() == []


def test_cannot_activate_rejected_or_unassessed_trial(client):
    assert patch(client, "rejected").status_code == 200
    accepted_trial(client)
    assert patch(client, "active").status_code == 409


def test_missing_reviewer_and_unsafe_content(client):
    result = client.patch("/lessons/L-test", json={"status": "approved", "revision": 1})
    assert result.status_code == 422
    result = patch(client, "edit", lesson="Hãy giảm giá 50 phần trăm cho khách hàng ngay lập tức.", objection="dat_qua")
    assert result.status_code == 409
    assert row(client)["version"] == 1


def test_interrupted_trial_is_recoverable(client):
    library = LessonLibrary()
    initial = row(client)
    library.mutate(initial["id"], initial["revision"], "test", "tester", lambda r: r.update(status="testing"))
    library.initialize({"lessons": []})
    assert row(client)["status"] == "approved"
    assert "gián đoạn" in row(client)["trial_error"]


def test_regenerated_original_after_edit_keeps_separate_evidence(client):
    library = LessonLibrary()
    original = row(client)
    patch(client, "edit", lesson="Hỏi thêm mục đích sử dụng trước khi đề xuất mẫu theo ngân sách.", objection="dat_qua")
    library.add([{**original, "call": "OTHER-CALL"}])
    records = library.list()
    assert len(records) == 2
    new = next(x for x in records if x["id"] != original["id"])
    library.add([{**original, "call": "THIRD-CALL"}])
    stored = next(x for x in library.list() if x["id"] == new["id"])
    assert len(stored["evidence"]) == 2
    assert len(next(x for x in library.list() if x["id"] == original["id"])["evidence"]) == 1


def test_trial_saves_draft_and_requires_human_assessment(client, monkeypatch):
    seen = []
    async def compare(record, *_):
        seen.append(record)
        return {"id": "draft-trial", "mode": "agent_sandbox", "version": record["version"],
                "fingerprint": fingerprint(record), "cases": [{"observable_ok": True}]}
    monkeypatch.setattr(lesson_routes, "compare", compare)
    draft = "Khi khách chê đắt, hỏi nhu cầu chính trước khi đề xuất mẫu phù hợp ngân sách."
    response = client.post("/lessons/L-test/trial", json={"revision": row(client)["revision"], "lesson": draft, "objection": "dat_qua"})
    assert response.status_code == 200
    for _ in range(100):
        if row(client)["status"] != "testing":
            break
        time.sleep(.01)
    saved = row(client)
    assert saved["status"] == "approved" and not saved.get("trial_error")
    assert saved["version"] == 2 and saved["quality_version"] == 2
    assert seen[0]["lesson"] == draft and seen[0]["version"] == 2
    assert saved["versions"][0]["version"] == 1
    assert patch(client, "active").status_code == 409
    assert patch(client, "assess", assessments=[True]).status_code == 200
    assert patch(client, "active").status_code == 200
    assert active_lessons()[0]["lesson"] == draft


def test_unsafe_or_rejected_draft_cannot_start_trial(client):
    initial = row(client)
    response = client.post("/lessons/L-test/trial", json={"revision": initial["revision"],
        "lesson": "Hứa giảm giá cho khách để chốt đơn nhanh hơn."})
    assert response.status_code == 409
    assert row(client)["version"] == initial["version"]
    assert row(client)["lesson"] == initial["lesson"]
    assert patch(client, "rejected").status_code == 200
    assert client.post("/lessons/L-test/trial", json={"revision": row(client)["revision"]}).status_code == 409


def test_empty_or_stale_trial_cannot_activate(client):
    patch(client, "approved")
    accepted_trial(client)
    saved = row(client)
    LessonLibrary().mutate(saved["id"], saved["revision"], "test", "tester", lambda r: r["trials"][-1].update(cases=[]))
    assert patch(client, "active").status_code == 409
    accepted_trial(client)
    saved = row(client)
    LessonLibrary().mutate(saved["id"], saved["revision"], "test", "tester", lambda r: r["trials"][-1].update(fingerprint="outdated"))
    assert patch(client, "active").status_code == 409
