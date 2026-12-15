"""Initialize runtime dependencies once, shared by the unified gateway and runtime image."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI

from app import CallAgent
from config.env import load_env_file
from core.backoffice.auth import AuthConfig, AuthService, init_auth_schema
from core.knowledge.chunk_meta import KbStore, init_kb_schema
from core.llm import ConfigStore, ModelStore, RuntimeConfig, init_registry_schema
from core.memory.db import open_pool
from core.backoffice.ops import OpsStore, init_ops_schema
from gateway.c5_routes import close_c5_runtime, open_c5_runtime
from gateway.integration_routes import close_integrations, open_integrations
from gateway.models_routes import set_prices
from gateway.qa_tickets import QaTicketStore
from gateway.ui_store import UiStore, init_ui_schema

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
    app.state.runtime_meta = {
        "source": "db" if saved else "env",
        "updated_at": saved["updated_at"] if saved else None,
        "updated_by": saved["updated_by"] if saved else None,
    }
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
                    db,
                    model=build_model(r["agent"].provider, r["agent"].model),
                    decider=LLMDecider(
                        factory=lambda: build_model(decider_role.provider, decider_role.model)
                    ),
                    observer=build_model(r["observer"].provider, r["observer"].model),
                    extractor=build_model(r["extractor"].provider, r["extractor"].model),
                    judge=Judge(
                        mode="off",
                        model=cfg.judge.model,
                        verify_mode=cfg.judge.verify,
                        approve_mode=cfg.judge.approve,
                    ),
                    memory_enabled=cfg.switches.memory_enabled,
                    retriever=retrievers[rag],
                    mcp=mcp,
                    callbacks=getattr(app.state, "callbacks", None),
                )
                agent.harness_filler = cfg.switches.filler
                app.state.agent, app.state.runtime, app.state.retriever = (
                    agent,
                    cfg,
                    retrievers[rag],
                )
                app.state.applied_at = datetime.now().isoformat(timespec="seconds")
                log.info(
                    "agent ready: %s (rag=%s, judge verify=%s approve=%s)",
                    cfg.model_label(),
                    rag,
                    cfg.judge.verify,
                    cfg.judge.approve,
                )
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
    from config.providers import provider, validate

    validate()
    from adapters.storage.documents import open_documents

    app.state.documents = open_documents()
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
        # AWS sessions load only their owner's calls on demand.
        app.state.calls = {} if provider("DEPLOYMENT_MODE") == "aws" else await app.state.ui_store.load_calls()
        await open_c5_runtime(app)
        runtime = await load_runtime(app)
        set_prices(app.state, await app.state.models.list(), runtime)
        await open_integrations(
            app, pool
        )  # Google Calendar / Sheets in the background; off without settings
        try:
            async with _agent(app, runtime):
                yield
        finally:
            await close_integrations(app)
            await close_c5_runtime(app)
