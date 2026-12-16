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
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import CallAgent
from config.env import load_env_file
from core.backoffice.auth import AuthConfig, AuthError, AuthService, init_auth_schema
from core.knowledge.chunk_meta import KbStore, init_kb_schema
from core.llm import ConfigStore, ModelStore, RuntimeConfig, init_registry_schema
from core.memory.db import open_pool
from core.backoffice.ops import OpsStore, init_ops_schema
from gateway.auth_routes import router as auth_router
from gateway.c5_routes import close_c5_runtime, open_c5_runtime
from gateway.c5_knowledge_routes import router as c5_knowledge_router
from gateway.c5_routes import router as c5_router
from gateway.call_routes import router as call_router
from gateway.console_routes import router as console_router
from gateway.copilot_routes import router as copilot_router
from gateway.customer_routes import router as customer_router
from gateway.dashboard_routes import router as dashboard_router
from gateway.integration_routes import close_integrations, open_integrations
from gateway.integration_routes import router as integration_router
from gateway.knowledge_routes import router as knowledge_router
from gateway.voice_routes import router as voice_router
from gateway.voice_stream_routes import router as voice_stream_router
from gateway.lesson_routes import router as lesson_router
from gateway.models_routes import set_prices
from gateway.models_routes import router as models_router
from gateway.qa_routes import router as qa_router
from gateway.qa_tickets import QaTicketStore
from gateway.shop_routes import finish_all, mount_shop
from gateway.ui_store import UiStore, init_ui_schema
from gateway.zalo_bot import open_zalo

log = logging.getLogger(__name__)


def _retriever(name: str, app: FastAPI | None = None, mcp=None):
    """The policy RAG retriever, warmed once; None when off or unavailable. With `HARNESS_RAG_VIA=mcp` it is a proxy to
    `mcp-knowledge` (the server warms the model itself and reads `kb_chunk_meta` from Postgres)."""
    if name == "none":
        return None
    if mcp is not None and "knowledge" in mcp.servers():
        from core.mcp.proxies import KnowledgeProxy

        return KnowledgeProxy(mcp, variant=name)
    from core.knowledge.retriever import QdrantRetriever

    meta_fn = (lambda: getattr(app.state, "kb_meta", {})) if app is not None else None
    retriever = QdrantRetriever.named(name, meta_of=meta_fn)
    try:
        retriever.warm_up()  # BGE-M3 load takes seconds; do it before the first call
    except Exception as exc:  # missing deps, Qdrant down, no index
        log.warning("RAG off (%s): %s: %s", name, type(exc).__name__, exc)
        return None
    return retriever


async def load_runtime(app: FastAPI) -> RuntimeConfig:
    """Runtime config: the `runtime` document when one was saved, else what `.env` says."""
    saved = await app.state.config.get("runtime")
    app.state.runtime_meta = {"source": "db" if saved else "env", "updated_at": saved["updated_at"] if saved else None,
                              "updated_by": saved["updated_by"] if saved else None}
    return RuntimeConfig.from_dict(saved["value"]) if saved else RuntimeConfig.from_env()


@asynccontextmanager
async def _agent(app: FastAPI, runtime: RuntimeConfig) -> AsyncIterator[None]:
    """The production agent for the lifetime of the server (unless `create_app` was given one), plus
    `app.state.rebuild(runtime)`: a new `CallAgent` for new calls when the roles change; MCP client, checkpoint DB and
    retriever are shared, so a rebuild takes milliseconds. Calls already open keep their agent object."""
    if getattr(app.state, "agent", None) is not None:
        app.state.runtime = runtime
        app.state.applied_at = datetime.now().isoformat(timespec="seconds")
        yield
        return
    from core.identity.decide import LLMDecider
    from core.agent.judge import Judge
    from core.llm.factory import build_model
    from core.mcp.client import MCPClient
    from core.mcp.servers import local_servers, rag_via, tool_timeout_s
    from core.memory.connect import open_db

    with MCPClient(local_servers(knowledge=rag_via() == "mcp"), timeout_s=tool_timeout_s()) as mcp:
        async with open_db() as db:
            retrievers: dict[str, object] = {}

            async def rebuild(cfg: RuntimeConfig) -> CallAgent:
                rag = cfg.switches.rag
                if rag not in retrievers:
                    retrievers[rag] = _retriever(rag, app, mcp)
                r = cfg.roles
                decider_role = r["decider"]
                agent = CallAgent(
                    db, model=build_model(r["agent"].provider, r["agent"].model),
                    decider=LLMDecider(factory=lambda: build_model(decider_role.provider, decider_role.model)),
                    observer=build_model(r["observer"].provider, r["observer"].model),
                    extractor=build_model(r["extractor"].provider, r["extractor"].model),
                    judge=Judge(mode="off", model=cfg.judge.model, verify_mode=cfg.judge.verify, approve_mode=cfg.judge.approve),
                    memory_enabled=cfg.switches.memory_enabled, retriever=retrievers[rag], mcp=mcp,
                    callbacks=getattr(app.state, "callbacks", None),
                )
                agent.harness_filler = cfg.switches.filler
                app.state.agent, app.state.runtime, app.state.retriever = agent, cfg, retrievers[rag]
                app.state.applied_at = datetime.now().isoformat(timespec="seconds")
                log.info("agent ready: %s (rag=%s, judge verify=%s approve=%s)", cfg.model_label(), rag, cfg.judge.verify, cfg.judge.approve)
                return agent

            app.state.rebuild = rebuild
            await rebuild(runtime)
            try:
                yield
            finally:
                app.state.agent = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    load_env_file()
    from gateway.lesson_routes import ready as ready_lessons
    await ready_lessons()
    config = AuthConfig()
    config.require_secret()  # fail at start, not at the first login
    async with open_pool() as pool:
        await init_auth_schema(pool)
        await init_registry_schema(pool)
        await init_kb_schema(pool)
        await init_ui_schema(pool)
        await init_ops_schema(pool)
        app.state.ops = OpsStore(pool)
        app.state.auth = AuthService(pool, config)
        app.state.models = ModelStore(pool)
        app.state.config = ConfigStore(pool)
        app.state.kb = KbStore(pool)
        app.state.ui_store = UiStore(pool)
        app.state.qa_store = QaTicketStore(pool)
        app.state.qa_bootstrapped = False
        await app.state.models.seed()
        await app.state.kb.seed()
        app.state.kb_meta = await app.state.kb.list_meta()
        app.state.calls = await app.state.ui_store.load_calls()
        await open_c5_runtime(app)
        runtime = await load_runtime(app)
        set_prices(app.state, await app.state.models.list(), runtime)
        await open_integrations(app, pool)  # Google Calendar / Sheets in the background; off without settings
        try:
            async with _agent(app, runtime):
                zalo = await open_zalo(app, pool)  # None without ZALO_BOT_TOKEN
                try:
                    yield
                finally:
                    if zalo:
                        await zalo.stop()
                    await finish_all(app)
        finally:
            await close_integrations(app)
            await close_c5_runtime(app)


def create_app(agent: CallAgent | None = None) -> FastAPI:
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
    app.include_router(auth_router)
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
    mount_shop(app)  # `/shop/*` and the website, only with HARNESS_STOREFRONT_DIR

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
