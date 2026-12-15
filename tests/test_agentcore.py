"""No AWS account, microphone or paid models. PostgreSQL uses a disposable schema."""

import os
from contextlib import asynccontextmanager
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from adapters.agentcore import SESSION_HEADER, validate_path
from config.cloud import pool_options
from core.memory.db import open_pool
from infra.agent_runtime import invocations
from infra.application_api.agentcore import AgentCore, SCHEMA, router


def test_neon_pool(monkeypatch):
    monkeypatch.setenv("DEPLOYMENT_MODE", "aws")
    monkeypatch.setenv("HARNESS_POSTGRES_POOL_SIZE", "2")
    with pytest.raises(RuntimeError, match="TLS"):
        pool_options("postgresql://example.org/db?sslmode=prefer", 4)
    cfg = pool_options("postgresql://example.org/db?sslmode=require", 10)
    assert cfg["min_size"] == 0 and cfg["max_size"] == 2 and cfg["check"]


def test_signed_url(monkeypatch):
    for key, value in {
        "AWS_ACCESS_KEY_ID": "offline",
        "AWS_SECRET_ACCESS_KEY": "dummy",
        "AWS_DEFAULT_REGION": "ap-southeast-1",
        "AGENT_RUNTIME_QUALIFIER": "DEFAULT",
        "AGENT_RUNTIME_ARN": "arn:aws:bedrock-agentcore:ap-southeast-1:123456789012:runtime/test-abc1234567",
    }.items():
        monkeypatch.setenv(key, value)
    sid = str(uuid4())
    url = urlsplit(AgentCore().url(sid))
    assert url.scheme == "wss" and url.path.endswith("/ws")
    params = parse_qs(url.query)
    assert params[SESSION_HEADER] == [sid] and params["qualifier"] == ["DEFAULT"]
    assert params["X-Amz-Expires"] == ["60"] and params["X-Amz-Signature"]


def test_cloud_secrets_scope(monkeypatch):
    from config.cloud import configure

    monkeypatch.setenv("DEPLOYMENT_MODE", "aws")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("APP_SECRET_ARN", "test-app")
    monkeypatch.setenv("MODEL_SECRET_ARN", "test-model")
    for name in ["HARNESS_POSTGRES_URI", "AUTH_JWT_SECRET", "DEEPSEEK_API_KEY"]:
        monkeypatch.setenv(name, "")
    secrets = {
        "test-app": '{"HARNESS_POSTGRES_URI":"postgresql://db.invalid/demo?sslmode=require","AUTH_JWT_SECRET":"local","DEEPSEEK_API_KEY":"wrong"}',
        "test-model": '{"DEEPSEEK_API_KEY":"test-only"}',
    }
    monkeypatch.setattr(
        "boto3.client",
        lambda _: SimpleNamespace(
            get_secret_value=lambda SecretId: {"SecretString": secrets[SecretId]}
        ),
    )
    configure(runtime=False)
    assert not os.environ["DEEPSEEK_API_KEY"]
    configure(runtime=True)
    assert os.environ["DEEPSEEK_API_KEY"] == "test-only"


def test_lost_call_cannot_reopen():
    app = FastAPI()
    app.state.auth = SimpleNamespace(authenticate=lambda _: SimpleNamespace(user_id="alice"))
    app.include_router(invocations.router)
    sid = str(uuid4())
    cmd = {"method": "POST", "session": sid, "path": f"/calls/{sid}/end", "token": "offline"}
    with TestClient(app) as client:
        assert client.post("/invocations", json=cmd).json()["status"] == 403
        assert (
            client.post("/invocations", json=cmd, headers={SESSION_HEADER: sid}).json()["status"]
            == 410
        )


def test_bootstrap_does_not_overwrite_existing_index(monkeypatch):
    import sys
    from infra.rag.indexer import handler

    index = SimpleNamespace(revision=lambda: b"already-active")
    monkeypatch.setattr("adapters.factory.vector_store", lambda: index)
    monkeypatch.setitem(
        sys.modules,
        "core.knowledge.sparse_colbert.impl.indexer",
        SimpleNamespace(reindex_chunks=lambda **kw: pytest.fail("unexpected overwrite")),
    )
    assert handler({"operation": "bootstrap"}) == {"initialized": False}


@pytest.mark.parametrize(
    "path", ["//other", "/calls/../invocations", "/invocations", "/auth/login", "/calls/%2F"]
)
def test_invalid_dispatch(path):
    from fastapi import HTTPException

    with pytest.raises(HTTPException):
        validate_path(path)


@pytest.fixture
def database(monkeypatch):
    uri = os.environ.get("HARNESS_POSTGRES_URI")
    if not uri:
        pytest.skip("requires test PostgreSQL")
    schema = "bridge_" + uuid4().hex
    with psycopg.connect(uri, autocommit=True, connect_timeout=3) as conn:
        conn.execute(f"CREATE SCHEMA {schema}")
        try:
            monkeypatch.setenv(
                "HARNESS_POSTGRES_URI",
                uri + ("&" if "?" in uri else "?") + f"options=-csearch_path%3D{schema}",
            )
            monkeypatch.setenv("AUTH_JWT_SECRET", "offline-test-" + "g" * 32)
            monkeypatch.setenv("AUTH_REQUIRED", "true")
            yield
        finally:
            conn.execute(f"DROP SCHEMA {schema} CASCADE")


def test_bridge_two_channels(database, monkeypatch):
    from gateway.api import create_app
    from tests.test_gateway_calls import fake_agent

    auth = SimpleNamespace(
        authenticate=lambda token: SimpleNamespace(
            user_id=token,
            session_id="login",
            username=token,
            email="test@example.org",
            display_name=token,
            role="staff",
        )
    )
    runtime = create_app(agent=fake_agent(), runtime_only=True)
    runtime.include_router(invocations.router)
    runtime.websocket("/ws")(invocations.audio)

    async def echo(ws, sid, sr):
        await ws.accept()
        await ws.send_json({"session": sid, "rate": sr})
        await ws.receive()

    monkeypatch.setattr("gateway.voice_stream_routes.stream_authorized", echo, raising=True)
    with TestClient(runtime) as rt:
        runtime.state.auth = auth

        class Offline:
            arn = "test"
            qualifier = "DEFAULT"

            def invoke(self, cmd):
                return rt.post(
                    "/invocations", json=cmd, headers={SESSION_HEADER: cmd["session"]}
                ).json()

            def url(self, sid):
                return f"/ws?{SESSION_HEADER}={sid}"

        @asynccontextmanager
        async def lifespan(app):
            async with open_pool() as pool:
                async with pool.connection() as conn:
                    await conn.execute(SCHEMA)
                app.state.pool = pool
                app.state.auth = auth
                app.state.bridge = Offline()
                yield

        api = FastAPI(lifespan=lifespan)
        api.include_router(router)
        who = {"Authorization": "Bearer alice"}
        other = {"Authorization": "Bearer bob"}
        with TestClient(api) as client:
            assert client.post("/calls").status_code == 401
            assert client.get("/auth/session", headers=who).json()["id"] == "alice"
            res = client.post(
                "/calls",
                headers=who,
                json={"identity": {"phone": "0984726714"}, "session_id": "untrusted"},
            )
            assert res.status_code == 200, res.text
            sid = res.json()["session_id"]
            assert sid != "untrusted"
        # A fresh Lambda environment must still find the binding in PostgreSQL.
        with TestClient(api) as client:
            path = f"/calls/{sid}"
            sign = path + "/voice/ws-url"
            assert client.post(sign, headers=other).status_code == 404
            assert client.post(path + "/end", headers=other).status_code == 404
            url = client.post(sign, headers=who)
            assert url.headers["cache-control"] == "no-store"
            with pytest.raises(WebSocketDisconnect):
                with rt.websocket_connect(f"/ws?{SESSION_HEADER}={uuid4()}"):
                    pass
            with rt.websocket_connect(url.json()["url"]) as ws:
                assert ws.receive_json() == {"session": sid, "rate": 16000}
                assert (
                    client.post(path + "/voice/barge", json={"heard": ""}, headers=who).status_code
                    == 200
                )
                turn = client.post(
                    path + "/turns?steps=1",
                    headers=who,
                    json={"text": "AirPure Y còn hàng không em"},
                )
                assert (
                    turn.status_code == 200 and "text/event-stream" in turn.headers["content-type"]
                )
                assert "done" in turn.text
                assert client.post(path + "/end", headers=who).status_code == 200
                assert ws.receive()["type"] == "websocket.close"
            assert client.post(sign, headers=who).status_code == 410
            with pytest.raises(WebSocketDisconnect):
                with rt.websocket_connect(url.json()["url"]):
                    pass
            assert client.post(path + "/end", headers=who).status_code == 410
            assert len(client.get("/calls", headers=who).json()["calls"]) == 1
            assert client.get("/calls", headers=other).json()["calls"] == []
