"""`harness-api`: HTTP gateway for the web UI (ui/): `/auth/*` (gateway/auth_routes.py) and `/calls/*` +
`/customers/*/timeline` around one `CallAgent` (gateway/call_routes.py), `/dashboard/*` (gateway/dashboard_routes.py).

Errors come back as `{"detail": {"code": ..., "message": ...}}` with `code` from `AuthError`.
Access tokens are read from `Authorization: Bearer` or the `access` cookie (the UI proxies requests
through Next.js rewrites, so the browser's cookies reach this server). Dependencies: `gateway/deps.py`.
The agent is built like the CLI (`gateway/cli.py`): the two MCP servers as subprocesses, Postgres for the
checkpoint, policy RAG and the model of each role per the runtime config (core/llm: the saved `runtime`
document, else `.env`). `PUT /runtime` rebuilds the agent for new calls. `create_app(agent=...)` skips that for tests.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from fastapi import FastAPI

from app import CallAgent
from config.env import load_env_file
from gateway.auth_routes import router as auth_router
from gateway.c5_knowledge_routes import router as c5_knowledge_router
from gateway.c5_routes import router as c5_router
from gateway.call_routes import router as call_router
from gateway.console_routes import router as console_router
from gateway.copilot_routes import router as copilot_router
from gateway.customer_routes import router as customer_router
from gateway.dashboard_routes import router as dashboard_router
from gateway.integration_routes import router as integration_router
from gateway.knowledge_routes import router as knowledge_router
from gateway.voice_routes import router as voice_router
from gateway.voice_stream_routes import router as voice_stream_router
from gateway.lesson_routes import router as lesson_router
from gateway.models_routes import router as models_router
from gateway.qa_routes import router as qa_router

from gateway.bootstrap import lifespan, load_runtime as load_runtime, _retriever as _retriever
from gateway.http import install_common
from gateway.customer_routes import listings


def create_app(agent: CallAgent | None = None, *, runtime_only: bool = False) -> FastAPI:
    app = FastAPI(title="Telesale gateway", lifespan=lifespan)
    app.state.agent = agent
    app.state.rebuild = None  # set by the lifespan when it builds the agent itself
    app.state.calls = {}
    app.state.kb_meta = {}
    app.state.ui_store = None
    app.state.qa_store = None
    app.state.qa_bootstrapped = False
    app.state.c5_store = None
    app.state.c5 = None
    app.state.c5_root = None
    app.state.regression_turn = None
    app.state.customer_store = app.state.callback_store = None  # CustomerStore / CallbackStore, built on first use
    app.state.ops = None  # OpsStore, opened by the lifespan (Dashboard tables)
    app.state.google = app.state.callbacks = app.state.callback_mirror = app.state.price_check = None
    app.state.role_prices = {}
    app.state.pings = {}  # provider name → last ping result
    app.state.retriever = getattr(agent, "_retriever", None) if agent is not None else None  # Tri thức "Thử tìm"
    install_common(app)
    if not runtime_only:
        app.include_router(auth_router)
        app.include_router(listings)
    app.include_router(call_router)
    app.include_router(models_router)
    app.include_router(knowledge_router)
    app.include_router(c5_router)
    app.include_router(c5_knowledge_router)
    app.include_router(qa_router)
    app.include_router(voice_router)
    app.include_router(voice_stream_router)
    app.include_router(dashboard_router)
    app.include_router(copilot_router)
    app.include_router(lesson_router)
    app.include_router(customer_router)
    app.include_router(console_router)
    app.include_router(integration_router)

    return app


app = create_app()


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

    import uvicorn
    load_env_file(".env.voice")  # machine voice settings win over .env; shell variables win over both
    load_env_file()
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else "auto"
    uvicorn.run(
        app,
        host=os.environ.get("API_HOST", "127.0.0.1"),
        port=int(os.environ.get("API_PORT", "8000")),
        loop=loop_factory,
    )


if __name__ == "__main__":
    main()
