"""`harness-api`: HTTP gateway for the web UI (ui/): `/auth/*` (gateway/auth_routes.py) and `/calls/*` +
`/customers/*/timeline` around one `CallAgent` (gateway/call_routes.py).

Errors come back as `{"detail": {"code": ..., "message": ...}}` with `code` from `AuthError`.
Access tokens are read from `Authorization: Bearer` or the `access` cookie (the UI proxies requests
through Next.js rewrites, so the browser's cookies reach this server). Dependencies: `gateway/deps.py`.
The agent is built like the CLI (`gateway/cli.py`): the two MCP servers as subprocesses, Postgres for the
checkpoint, policy RAG per `HARNESS_RAG` (default sparse_colbert; `none` = off). `create_app(agent=...)` skips
that for tests.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import CallAgent
from config.env import load_env_file, optional_env
from core.auth import AuthConfig, AuthError, AuthService, init_auth_schema
from core.memory.db import open_pool
from gateway.auth_routes import router as auth_router
from gateway.call_routes import router as call_router

log = logging.getLogger(__name__)


def _retriever():
    name = optional_env("HARNESS_RAG", "sparse_colbert")
    if name == "none":
        return None
    from core.loop.knowledge import QdrantRetriever

    retriever = QdrantRetriever.named(name)
    try:
        retriever.warm_up()  # BGE-M3 load takes seconds; do it before the first call
    except Exception as exc:  # missing deps, Qdrant down, no index
        log.warning("RAG off (%s): %s: %s", name, type(exc).__name__, exc)
        return None
    return retriever


@asynccontextmanager
async def _agent(app: FastAPI) -> AsyncIterator[None]:
    """The production agent for the lifetime of the server (unless `create_app` was given one)."""
    if getattr(app.state, "agent", None) is not None:
        yield
        return
    from core.loop.llm import build_model
    from core.mcp.client import MCPClient
    from core.mcp.servers import local_servers, tool_timeout_s
    from core.memory.connect import open_db

    with MCPClient(local_servers(), timeout_s=tool_timeout_s()) as mcp:
        async with open_db() as db:
            app.state.agent = CallAgent(db, retriever=_retriever(), observer=build_model(), mcp=mcp)
            try:
                yield
            finally:
                app.state.agent = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    load_env_file()
    config = AuthConfig()
    config.require_secret()  # fail at start, not at the first login
    async with open_pool() as pool:
        await init_auth_schema(pool)
        app.state.auth = AuthService(pool, config)
        async with _agent(app):
            yield


def create_app(agent: CallAgent | None = None) -> FastAPI:
    app = FastAPI(title="Telesale gateway", lifespan=lifespan)
    app.state.agent = agent
    app.state.calls = {}
    app.include_router(auth_router)
    app.include_router(call_router)

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, exc: AuthError) -> JSONResponse:
        status = 409 if exc.code == "conflict" else 400 if exc.code == "invalid_value" else 401
        return JSONResponse({"detail": {"code": exc.code, "message": exc.message}}, status_code=status)

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True}

    return app


app = create_app()


def main() -> None:
    import uvicorn

    load_env_file()
    uvicorn.run("gateway.api:app", host=os.environ.get("API_HOST", "127.0.0.1"), port=int(os.environ.get("API_PORT", "8000")))
