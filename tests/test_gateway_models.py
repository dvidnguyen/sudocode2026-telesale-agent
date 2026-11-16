"""`/models`, `/providers`, `/runtime` through the ASGI app with a fake agent (no provider key needed; env pinned)."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from config.env import load_env_file, optional_env
from core.llm_registry import RuntimeConfig, providers
from core.llm_registry.store import SEED
from gateway.api import create_app
from tests.test_gateway_calls import fake_agent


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
    # pin what `.env` would otherwise decide (load_env_file never overrides)
    monkeypatch.setenv("HARNESS_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-5.4-mini")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("TYPESAFE_API_KEY", "ts-test")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "")  # empty = no key (deleting would let .env refill it)
    monkeypatch.setenv("HARNESS_JUDGE", "shadow")
    monkeypatch.setenv("HARNESS_JUDGE_VERIFY", "shadow")
    monkeypatch.setenv("HARNESS_JUDGE_APPROVE", "shadow")
    try:
        with TestClient(create_app(agent=fake_agent())) as c:
            yield c
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


def test_catalog_is_seeded_and_editable(client):
    body = client.get("/models").json()
    assert body["summary"]["total"] == len(SEED) and body["summary"]["providers_with_key"] >= 3  # openai, typesafe, local
    by = {(m["provider"], m["model"]): m for m in body["models"]}
    assert by[("openai", "gpt-5.4-mini")]["enabled"] is True and by[("deepseek", "deepseek-chat")]["enabled"] is False
    gpt41 = by[("openai", "gpt-4.1-mini")]
    r = client.patch(f"/models/{gpt41['id']}", json={"price_in": 0.5, "price_out": 2.0, "note": "test"})
    assert r.status_code == 200 and r.json()["price_in"] == 0.5 and r.json()["note"] == "test"
    # the agent's model cannot be switched off while a role runs on it
    r = client.patch(f"/models/{by[('openai', 'gpt-5.4-mini')]['id']}", json={"enabled": False})
    assert r.status_code == 409 and r.json()["detail"]["code"] == "model_in_use" and "agent" in r.json()["detail"]["roles"]
    r = client.post("/models", json={"provider": "openai", "model": "gpt-5.5", "kind": "chat", "tool_call": True, "source": "discovered"})
    assert r.status_code == 200 and r.json()["enabled"] is False and r.json()["source"] == "discovered"
    assert client.post("/models", json={"provider": "nope", "model": "x"}).status_code == 400


def test_runtime_from_env_then_saved_and_rebuilt(client):
    before = client.get("/runtime").json()
    assert before["source"] == "env" and before["model_label"] == "openai/gpt-5.4-mini"
    assert before["runtime"]["roles"]["judge"] == {"model": "jev-1.14.0", "verify": "shadow", "approve": "shadow"}
    rebuilt = []

    async def rebuild(cfg: RuntimeConfig):
        rebuilt.append(cfg.model_label() + " observer=" + cfg.roles["observer"].label())
        client.app.state.runtime = cfg
    client.app.state.rebuild = rebuild
    body = before["runtime"]
    body["roles"]["observer"] = {"provider": "openai", "model": "gpt-4.1-mini"}
    body["roles"]["judge"]["approve"] = "on"
    body["switches"]["filler"] = False
    r = client.put("/runtime", json=body)
    assert r.status_code == 200, r.text
    assert r.json()["source"] == "db" and rebuilt == ["openai/gpt-5.4-mini observer=openai/gpt-4.1-mini"]
    after = client.get("/runtime").json()
    assert after["runtime"]["roles"]["observer"]["model"] == "gpt-4.1-mini" and after["runtime"]["switches"]["filler"] is False
    # a disabled model is refused with the reasons, nothing rebuilt
    body["roles"]["agent"] = {"provider": "deepseek", "model": "deepseek-chat"}
    r = client.put("/runtime", json=body)
    assert r.status_code == 400 and "agent: deepseek/deepseek-chat" in r.json()["detail"]["problems"][0] and len(rebuilt) == 1


def test_provider_ping_reports_discovered_models(client, monkeypatch):
    async def fake_ping(name: str) -> dict:
        return {"ok": True, "ms": 12, "at": "2026-11-16T00:00:00", "error": None, "models": ["gpt-5.4-mini", "gpt-5.5", "gpt-4.1-mini"]}
    monkeypatch.setattr(providers, "ping", fake_ping)
    r = client.post("/providers/openai/ping")
    assert r.status_code == 200 and r.json()["last_ping"]["ok"] is True and r.json()["last_ping"]["discovered"] == ["gpt-5.5"]
    listed = {p["name"]: p for p in client.get("/providers").json()["providers"]}
    assert listed["openai"]["has_key"] is True and listed["deepseek"]["has_key"] is False and listed["openai"]["last_ping"]["ms"] == 12
    assert "sk-test" not in r.text and "sk-test" not in client.get("/providers").text
    assert client.get("/models").json()["summary"]["providers_ok"] == 1
    assert client.post("/providers/nope/ping").status_code == 404


def test_writes_need_a_supervisor_when_the_gate_is_on(client, monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    assert client.get("/models").status_code == 401
    assert client.put("/runtime", json={}).status_code == 401
