"""Independent HTTP endpoints with no call registry, inference or background workers."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from mangum import Mangum

from config.env import load_env_file
from config.providers import provider
from config.cloud import configure
from core.backoffice.auth import AuthConfig, AuthService, init_auth_schema
from core.backoffice.ops import OpsStore, init_ops_schema
from core.memory.db import open_pool
from gateway.auth_routes import router as auth
from gateway.customer_routes import listings
from gateway.http import install_common


@asynccontextmanager
async def lifespan(app):
    load_env_file()
    config = AuthConfig()
    config.require_secret()
    async with open_pool() as pool:
        cloud = provider("DEPLOYMENT_MODE") == "aws"
        if cloud:
            from infra.application_api.agentcore import AgentCore, SCHEMA

            app.state.pool = pool
            if not hasattr(app.state, "bridge"):
                app.state.bridge = AgentCore()
        # Mangum starts the ASGI lifespan on every invocation. Run DDL only once
        # per Lambda environment, and never carry a closed pool into a later request.
        if not cloud or not getattr(app.state, "initialized", False):
            if cloud:
                async with pool.connection() as conn:
                    await conn.execute(SCHEMA)
            await init_auth_schema(pool)
            await init_ops_schema(pool)
            app.state.initialized = True
        app.state.auth = AuthService(pool, config)
        app.state.ops = OpsStore(pool)
        app.state.customer_store = app.state.callback_store = None
        yield


configure(runtime=False)
app = FastAPI(lifespan=lifespan)
install_common(app)
app.include_router(auth)
app.include_router(listings)
if provider("DEPLOYMENT_MODE") == "aws":
    from infra.application_api.agentcore import router

    app.include_router(router)
handler = Mangum(app)
