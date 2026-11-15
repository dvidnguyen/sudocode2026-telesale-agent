"""`harness-api`: HTTP gateway for the web UI (ui/). Auth now; `/calls/*` around `CallAgent` next.

Errors come back as `{"detail": {"code": ..., "message": ...}}` with `code` from `AuthError`.
Access tokens are read from `Authorization: Bearer` or the `access` cookie (the UI proxies requests
through Next.js rewrites, so the browser's cookies reach this server). Dependencies: `gateway/deps.py`.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from config.env import load_env_file
from core.auth import AuthConfig, AuthError, AuthService, init_auth_schema
from core.memory.db import open_pool
from gateway.auth_routes import router as auth_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    load_env_file()
    config = AuthConfig()
    config.require_secret()  # fail at start, not at the first login
    async with open_pool() as pool:
        await init_auth_schema(pool)
        app.state.auth = AuthService(pool, config)
        yield


def create_app() -> FastAPI:
    app = FastAPI(title="Telesale gateway", lifespan=lifespan)
    app.include_router(auth_router)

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
