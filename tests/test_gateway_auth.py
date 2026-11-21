"""`/auth/*` through the ASGI app with lifespan (real Postgres, throwaway schema; skips when unreachable)."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from config.env import load_env_file, optional_env
from core.backoffice.auth.service import AuthService
from gateway.api import create_app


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
    monkeypatch.setenv("AUTH_ACCESS_TTL_MINUTES", "30")
    try:
        with TestClient(create_app()) as c:  # `with` runs the lifespan (pool + schema)
            auth: AuthService = c.app.state.auth
            c.portal.call(auth.create_user, "an", "an@example.com", "matkhau123", "Nguyễn Văn An")
            yield c
    finally:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
        admin.close()


def test_login_me_refresh_logout(client):
    r = client.post("/auth/login", json={"login": "an", "password": "matkhau123"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user"] == {
        "id": body["user"]["id"], "username": "an", "email": "an@example.com", "display_name": "Nguyễn Văn An",
        "role": "staff", "status": "active", "phone": None, "avatar": None,
    }
    assert "password" not in r.text and "salt" not in r.text

    # bearer header and cookie both work
    assert client.get("/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"}).json()["username"] == "an"
    assert client.get("/auth/me", cookies={"access": body["access_token"]}).status_code == 200

    r = client.post("/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert r.status_code == 200 and r.json()["refresh_token"] != body["refresh_token"]
    rotated = r.json()

    r = client.post("/auth/refresh", json={"refresh_token": body["refresh_token"]})  # reuse of the old one
    assert r.status_code == 401 and r.json()["detail"]["code"] == "token_reused"

    r = client.post("/auth/logout", json={"refresh_token": rotated["refresh_token"]})
    assert r.json() == {"revoked": False}  # session already revoked by the reuse detection
    r = client.post("/auth/refresh", json={"refresh_token": rotated["refresh_token"]})
    assert r.json()["detail"]["code"] == "session_revoked"


def test_logout_with_valid_access_token(client):
    body = client.post("/auth/login", json={"login": "an@example.com", "password": "matkhau123"}).json()
    r = client.post("/auth/logout", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert r.json() == {"revoked": True}
    assert client.post("/auth/refresh", json={"refresh_token": body["refresh_token"]}).status_code == 401


def test_errors_have_stable_codes(client):
    assert client.get("/auth/me").json()["detail"]["code"] == "unauthenticated"
    assert client.get("/auth/me", headers={"Authorization": "Bearer nope"}).json()["detail"]["code"] == "invalid_token"
    r = client.post("/auth/login", json={"login": "an", "password": "sai"})
    assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_credentials"
    assert client.post("/auth/refresh", json={"refresh_token": "nope"}).json()["detail"]["code"] == "invalid_token"
    assert client.get("/health").json() == {"ok": True}
