"""`/models`, `/providers`, `/runtime`: the Models page (docs/specs/models-page.md). No AI logic: a catalog, provider
checks, and which model each role uses; `PUT /runtime` asks the lifespan's `rebuild` for a new agent."""

from __future__ import annotations

import statistics

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from core.llm_registry import ConfigStore, ModelStore, RuntimeConfig
from core.llm_registry import providers as prov
from gateway.deps import optional_user, supervisor_or_open

router = APIRouter(tags=["models"], dependencies=[Depends(optional_user)])
KINDS = ("chat", "judge", "embedding")


class ModelIn(BaseModel):
    provider: str
    model: str = Field(min_length=1, max_length=80)
    kind: str = "chat"
    tool_call: bool = False
    source: str = "manual"


class ModelPatch(BaseModel):
    price_in: float | None = Field(None, ge=0)
    price_out: float | None = Field(None, ge=0)
    tool_call: bool | None = None
    enabled: bool | None = None
    note: str | None = Field(None, max_length=200)


def models_store(request: Request) -> ModelStore:
    return request.app.state.models


def config_store(request: Request) -> ConfigStore:
    return request.app.state.config


def runtime_of(request: Request) -> RuntimeConfig:
    return request.app.state.runtime


def price_of(models: list[dict], provider: str, model: str) -> tuple[float | None, float | None]:
    for m in models:
        if m["provider"] == provider and m["model"] == model:
            return m["price_in"], m["price_out"]
    return None, None


def role_prices(models: list[dict], cfg: RuntimeConfig) -> dict[str, tuple[float | None, float | None]]:
    """Role → (input, output) USD per 1M tokens of the model the runtime gives that role."""
    return {role: price_of(models, r.provider, r.model) for role, r in cfg.roles.items()}


async def refresh_prices(request: Request) -> None:
    """Cache of each role's prices for the call cost (gateway/call_routes.py); `prices` = the agent's, per turn."""
    set_prices(request.app.state, await models_store(request).list(), runtime_of(request))


def set_prices(state, models: list[dict], cfg: RuntimeConfig) -> None:
    state.role_prices = role_prices(models, cfg)
    state.prices = state.role_prices["agent"]


def _runtime_view(request: Request) -> dict:
    cfg = runtime_of(request)
    meta = getattr(request.app.state, "runtime_meta", {}) or {}
    return {"runtime": cfg.to_dict(), "model_label": cfg.model_label(), "applied_at": getattr(request.app.state, "applied_at", None),
            "source": meta.get("source", "env"), "updated_at": meta.get("updated_at"), "updated_by": meta.get("updated_by")}


@router.get("/models")
async def list_models(request: Request) -> dict:
    models = await models_store(request).list()
    pings = request.app.state.pings
    ops = getattr(request.app.state, "ops", None)
    if ops is not None:  # ended calls stored by the gateway (survives restarts; same numbers as the Dashboard)
        cost, priced = await ops.cost_per_call()
    else:
        calls = [c for c in request.app.state.calls.values() if c.get("ended") and c.get("cost_usd") is not None]
        cost, priced = (round(statistics.mean(c["cost_usd"] for c in calls), 4) if calls else None), len(calls)
    return {
        "models": models,
        "summary": {
            "total": len(models), "enabled": sum(1 for m in models if m["enabled"]),
            "providers_with_key": sum(1 for n in prov.PROVIDERS if prov.has_key(n)),
            "providers_ok": sum(1 for p in pings.values() if p.get("ok")),
            "providers_failed": sum(1 for p in pings.values() if not p.get("ok")),
            "cost_per_call_usd": cost,
            "calls_priced": priced,
        },
    }


@router.post("/models", dependencies=[Depends(supervisor_or_open)])
async def add_model(body: ModelIn, request: Request) -> dict:
    if body.provider not in prov.PROVIDERS:
        raise HTTPException(400, {"code": "invalid_value", "message": f"provider {body.provider!r} không có"})
    if body.kind not in KINDS:
        raise HTTPException(400, {"code": "invalid_value", "message": "kind phải là chat | judge | embedding"})
    source = body.source if body.source in ("manual", "discovered") else "manual"
    return await models_store(request).add(body.provider, body.model.strip(), body.kind, body.tool_call, source=source)


@router.patch("/models/{model_id}", dependencies=[Depends(supervisor_or_open)])
async def patch_model(model_id: str, body: ModelPatch, request: Request) -> dict:
    store = models_store(request)
    current = await store.get(model_id)
    if not current:
        raise HTTPException(404, {"code": "not_found", "message": "không có model này"})
    if body.enabled is False:
        used = runtime_of(request).uses(current["provider"], current["model"])
        if used:
            raise HTTPException(409, {"code": "model_in_use", "message": f"đang dùng cho: {', '.join(used)}", "roles": used})
    updated = await store.update(model_id, **body.model_dump(exclude_none=True))
    await refresh_prices(request)
    return updated


@router.get("/providers")
async def list_providers(request: Request) -> dict:
    pings = request.app.state.pings
    return {"providers": [{**prov.status(n), "last_ping": pings.get(n)} for n in prov.PROVIDERS]}


@router.post("/providers/{name}/ping", dependencies=[Depends(supervisor_or_open)])
async def ping_provider(name: str, request: Request) -> dict:
    if name not in prov.PROVIDERS:
        raise HTTPException(404, {"code": "not_found", "message": "không có provider này"})
    result = await prov.ping(name)
    known = {m["model"] for m in await models_store(request).list() if m["provider"] == name}
    result["discovered"] = [m for m in result.pop("models", []) if m not in known]
    request.app.state.pings[name] = result
    return {**prov.status(name), "last_ping": result}


@router.get("/runtime")
async def get_runtime(request: Request) -> dict:
    return _runtime_view(request)


@router.put("/runtime", dependencies=[Depends(supervisor_or_open)])
async def put_runtime(body: dict, request: Request, user=Depends(optional_user)) -> dict:
    cfg = RuntimeConfig.from_dict(body)
    problems = cfg.problems(await models_store(request).list())
    if problems:
        raise HTTPException(400, {"code": "invalid_runtime", "message": "; ".join(problems), "problems": problems})
    await config_store(request).put("runtime", cfg.to_dict(), by=getattr(user, "display_name", None))
    saved = await config_store(request).get("runtime")
    request.app.state.runtime_meta = {"source": "db", "updated_at": saved["updated_at"], "updated_by": saved["updated_by"]}
    rebuild = getattr(request.app.state, "rebuild", None)
    if rebuild is not None:
        await rebuild(cfg)  # new calls use the new agent; open calls keep theirs
    else:
        request.app.state.runtime = cfg
    await refresh_prices(request)
    return _runtime_view(request)
