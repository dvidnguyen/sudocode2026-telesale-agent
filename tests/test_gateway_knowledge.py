"""`/knowledge/*` through the ASGI app with a fake agent (Postgres throwaway schema; skips when unreachable)."""

from __future__ import annotations

import asyncio
import sys
import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from config.env import load_env_file, optional_env
from core.knowledge.retriever import FakeRetriever
from gateway.api import create_app
from tests.test_gateway_calls import fake_agent

DOCS = [{"chunk_id": "DT-03", "source_file": "chinh-sach-doi-tra.md", "title": "Đổi size", "text": "Lần đầu miễn phí.", "score": 6.0}]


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
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    try:
        agent = fake_agent()
        agent._retriever = FakeRetriever(DOCS)  # what `app.state.retriever` reads for a test agent
        opts = {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else None
        with TestClient(create_app(agent=agent), backend_options=opts) as c:
            yield c
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


def test_docs_are_seeded_and_editable(client):
    body = client.get("/knowledge/docs").json()
    btc_docs = [d for d in body["docs"] if not d["chunk_id"].startswith("TEAMGAP-")]
    assert len(btc_docs) == 99 and body["summary"]["total"] == len(body["docs"]) and body["summary"]["by_status"]["noi_bo"] == 4 and body["summary"]["by_status"]["het_hieu_luc"] == 5
    by = {d["chunk_id"]: d for d in body["docs"]}
    assert by["DT-OLD-01"]["effective_to"] == "2026-10-01" and by["KM-06"]["rewrite_text"] and by["FAQ-01"]["source"] is None
    r = client.patch("/knowledge/docs/FAQ-01", json={"status": "an", "note": "trùng"})
    assert r.status_code == 200 and r.json()["status"] == "an" and r.json()["source"] == "manual"
    r = client.patch("/knowledge/docs/FAQ-01", json={"clear": ["note"]})
    assert r.status_code == 200 and r.json()["note"] is None and r.json()["status"] == "an"
    assert client.patch("/knowledge/docs/FAQ-01", json={"status": "maybe"}).status_code == 400
    assert client.patch("/knowledge/docs/NOPE-1", json={"status": "an"}).status_code == 404
    assert client.get("/knowledge/docs").json()["summary"]["edited"] == 1


def test_search_playbook_changelog_catalog(client):
    out = client.get("/knowledge/search", params={"q": "đổi size"}).json()
    assert out["kept"] == ["DT-03"] and out["candidates"][0]["kept"] is True
    pb = client.get("/knowledge/playbook").json()
    assert pb["meta"]["version"] and any(s["heading"].startswith("Chốt đơn") for s in pb["sections"])
    cl = client.get("/knowledge/changelog").json()
    assert cl["entries"][0]["chunk_id"] == "CL-01" and cl["entries"][0]["effective"] == "2026-10-01"
    cat = client.get("/knowledge/catalog").json()
    assert len(cat["products"]) == 40 and len(cat["promotions"]) == 13 and cat["inventory"]["reference_date"] == "2026-10-15"
