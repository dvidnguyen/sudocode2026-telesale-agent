"""`/console/*`: setup helpers of the test console (site `/test-console`, docs/specs/test-console.md).

No AI logic: the CRM list is the BTC seed (read only), a fresh identity is checked against the CRM and the memory's
known new callers, and the ASR model swap rebuilds `LiveASR` inside the voice runtime. Calls themselves go through
`/calls/*` (`POST /calls/{id}/turns?steps=1` streams the graph steps).
"""

from __future__ import annotations

import json
import os
import secrets
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from core.asr.config import ASR_MODELS, ASRConfig
from core.identity import resolve
from core.voice import VoiceRuntime
from core.voice.asr import LiveASR
from adapters import factory
from config.providers import provider
from gateway.call_routes import DEFAULT_ON, get_agent, registry
from gateway.deps import optional_user, supervisor_or_open
from gateway.voice_routes import _utterance, voice_runtime

router = APIRouter(tags=["console"], dependencies=[Depends(optional_user)])
CRM_SEED = Path(__file__).resolve().parents[1] / "BTC-Data-Vong1-TEAMS" / "catalog" / "crm_seed.json"
CHANNELS = [
    {"id": "hotline", "label": "Hotline (SĐT)", "kind": "phone"},
    {"id": "zalo_oa", "label": "Zalo OA", "kind": "zalo_id"},
    {"id": "chat_fanpage", "label": "Fanpage Facebook", "kind": "fb_id"},
]
KINDS = {c["kind"] for c in CHANNELS}


@lru_cache(maxsize=1)
def _crm_customers() -> list[dict]:
    rows = json.loads(CRM_SEED.read_text(encoding="utf-8")).get("customers", [])
    return [{"customer_id": r["customer_id"], "name": r.get("name"), "honorific": r.get("honorific"), "region": r.get("region"),
             "phone": r.get("phone"), "zalo_id": r.get("zalo_id"), "fb_id": r.get("fb_id"), "n_orders": len(r.get("orders") or [])}
            for r in rows]


CPP = "whisper_cpp"  # the same model behind a local whisper-server, offered when this machine is set up for it


def _asr_options(current: str | None = None) -> list[dict]:
    if provider("ASR_TRANSPORT") != "local":
        return [{"id": CPP, "model_id": "whisper-server (ggml)"}]
    options = [{"id": k, "model_id": v["model_id"]} for k, v in ASR_MODELS.items()]
    if current == CPP or os.environ.get("ASR_BACKEND") == CPP:
        options.insert(0, {"id": CPP, "model_id": "whisper-server (ggml)"})
    return options


def _asr_state(request: Request) -> dict:
    """Current ASR model; when the env's ASR settings are invalid, `current` is None and `error` says why (the page can
    still pick a model: `PUT /console/asr` replaces the broken ASR)."""
    try:
        runtime = voice_runtime(request)
    except HTTPException:
        raise
    except Exception as exc:
        return {"current": None, "model_id": None, "device": None, "loaded": False, "options": _asr_options(),
                "error": str(exc)[:200]}
    cfg = runtime.asr.config
    current = CPP if cfg.backend == CPP else next(
        (k for k, v in ASR_MODELS.items() if v["model_id"] == cfg.model_name), cfg.model_name)
    return {"current": current, "model_id": cfg.model_name, "device": cfg.device, "loaded": runtime.asr.loaded,
            "options": _asr_options(current), "error": None}


@router.get("/console/options")
async def options(request: Request) -> dict:
    try:
        asr = _asr_state(request)
    except HTTPException:  # agent not ready: the page still works once it is
        asr = None
    return {"channels": CHANNELS, "crm": _crm_customers(), "default_on": DEFAULT_ON, "asr": asr}


class FreshBody(BaseModel):
    kind: str = "phone"


@router.post("/console/fresh-identity")
async def fresh_identity(body: FreshBody, request: Request) -> dict:
    """An identifier that is in neither the CRM nor the memory's known new callers: a first-time customer."""
    if body.kind not in KINDS:
        raise HTTPException(400, {"code": "invalid_value", "message": "kind phải là phone | zalo_id | fb_id"})
    if body.kind != "phone":
        return {"kind": body.kind, "value": f"{body.kind.split('_')[0]}_test_{secrets.token_hex(3)}"}
    taken = {c["phone"] for c in _crm_customers()}
    memory = getattr(get_agent(request).context, "long_term_memory", None)
    for _ in range(30):
        phone = "09" + "".join(secrets.choice("0123456789") for _ in range(8))
        if phone in taken or (memory is not None and await memory.new_customer_id(phone)):
            continue
        return {"kind": "phone", "value": phone}
    raise HTTPException(503, {"code": "no_free_number", "message": "không sinh được số chưa dùng"})


class ResetBody(BaseModel):
    identity: dict[str, str]


@router.post("/console/reset-memory", dependencies=[Depends(supervisor_or_open)])
async def reset_memory(body: ResetBody, request: Request) -> dict:
    """Wipe what earlier test calls wrote for this caller: a CRM customer is back to the BTC seed, a typed number is a
    first-time caller again. Same CRM lookup as `start_call`; a phone shared by several CRM customers resets them all."""
    identity = {k: v.strip() for k, v in body.identity.items() if k in KINDS and v.strip()}
    if not identity:
        raise HTTPException(400, {"code": "invalid_value", "message": "cần phone | zalo_id | fb_id"})
    agent = get_agent(request)
    memory = getattr(agent.context, "long_term_memory", None)
    if memory is None:
        raise HTTPException(503, {"code": "memory_off", "message": "bộ nhớ dài hạn chưa bật"})
    customer = resolve(identity, agent.crm)
    phone = identity.get("phone")
    if customer["status"] == "known":
        ids = [customer["customer_id"]]
    elif customer.get("candidates"):
        ids = [c["customer_id"] for c in customer["candidates"]]
    else:
        known_id = await memory.new_customer_id(phone) if phone else None
        ids = [known_id] if known_id else []
    deleted = await memory.reset(ids, phone=phone if customer["status"] == "unknown" else None)
    return {"ok": True, "customer_ids": ids, **deleted}


class AsrBody(BaseModel):
    model: str


@router.get("/console/asr")
async def get_asr(request: Request) -> dict:
    return _asr_state(request)


@router.put("/console/asr", dependencies=[Depends(supervisor_or_open)])
async def put_asr(body: AsrBody, request: Request) -> dict:
    """Swap the ASR model of the voice runtime (loaded on the next utterance or `POST /voice/warmup`)."""
    allowed = [o["id"] for o in _asr_options()]
    if body.model not in allowed:
        raise HTTPException(400, {"code": "invalid_value", "message": f"model phải là {' | '.join(allowed)}"})
    env = {k: v for k, v in os.environ.items() if k not in ("ASR_BACKEND", "ASR_MODEL_NAME")}
    chosen = {"ASR_BACKEND": CPP} if body.model == CPP else {"ASR_MODEL": body.model}
    try:
        asr = factory.asr() if provider("ASR_TRANSPORT") != "local" else LiveASR(ASRConfig.from_env({**env, **chosen}))
    except ValueError as exc:
        raise HTTPException(400, {"code": "invalid_asr_config", "message": str(exc)[:200]}) from exc
    try:
        runtime = voice_runtime(request)
    except HTTPException:
        raise
    except Exception:  # the env's ASR settings were broken: start the voice runtime over with the chosen model
        request.app.state.voice = VoiceRuntime(get_agent(request), asr=asr)
        request.app.state.voice_warmup = None
        return _asr_state(request)
    open_voice = [sid for sid, info in registry(request).items() if not info["ended"] and sid in runtime._calls]
    if open_voice:
        raise HTTPException(409, {"code": "voice_call_open", "message": "đang có cuộc voice mở, kết thúc trước khi đổi ASR"})
    runtime.asr = asr
    request.app.state.voice_warmup = None
    try:  # free the previous model's GPU memory when torch is around
        import gc

        gc.collect()
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
    return _asr_state(request)


@router.post("/console/asr/test")
async def asr_test(request: Request) -> dict:
    """One WAV utterance → what the current ASR model hears (no agent turn)."""
    wav = await _utterance(request)
    try:
        runtime = voice_runtime(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, {"code": "asr_unavailable", "message": f"ASR chưa cấu hình đúng: {str(exc)[:160]}"}) from exc
    heard = await runtime.asr.transcribe(wav)
    return {"text": heard.text, "asr_ms": heard.asr_ms, "audio_s": round(heard.audio_s, 2), "error": heard.error,
            "model": _asr_state(request)["current"]}
