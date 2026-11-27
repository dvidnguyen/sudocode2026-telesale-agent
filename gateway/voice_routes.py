"""`/calls/{id}/voice/*`: the voice call of the web UI (docs/architecture/voice/voicestream/README.md).

No AI logic here: `core.voice.VoiceRuntime` does ASR → `CallAgent.respond_stream` → TN → TTS; these routes only
move audio in (one WAV utterance per request, cut by the browser's VAD) and stream events out as SSE, like
`POST /calls/{id}/turns`. Each agent turn is added to the call registry, so the inbox and the Trace page see it.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.requests import HTTPConnection
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from core.voice import VoiceRuntime
from gateway.call_routes import _customer_public, _prices, _turn_row, get_agent, registry
from gateway.deps import optional_user

log = logging.getLogger(__name__)
router = APIRouter(tags=["voice"], dependencies=[Depends(optional_user)])
MAX_UTTERANCE_BYTES = 4 * 1024 * 1024  # ~2 min of 16 kHz mono PCM16


def voice_runtime(request: HTTPConnection) -> VoiceRuntime:
    agent = get_agent(request)
    runtime = getattr(request.app.state, "voice", None)
    if runtime is None:
        runtime = request.app.state.voice = VoiceRuntime(agent)
    runtime.agent = agent  # the agent may have been rebuilt from the Models page
    return runtime


def _open_call(request: HTTPConnection, session_id: str) -> dict:
    info = registry(request).get(session_id)
    if not info:
        raise HTTPException(404, {"code": "not_found", "message": "không có cuộc gọi này"})
    if info["ended"]:
        raise HTTPException(409, {"code": "call_ended", "message": "cuộc gọi đã kết thúc"})
    if info.get("mode") == "copilot":  # v1: copilot is chat only
        raise HTTPException(409, {"code": "copilot_mode", "message": "cuộc đang ở chế độ copilot"})
    return info


async def _utterance(request: Request) -> bytes:
    body = await request.body()
    if not body:
        raise HTTPException(400, {"code": "empty_audio", "message": "không có audio"})
    if len(body) > MAX_UTTERANCE_BYTES:
        raise HTTPException(413, {"code": "audio_too_large", "message": "câu nói quá dài"})
    return body


def _sse(events: AsyncIterator[dict]) -> StreamingResponse:
    async def frames() -> AsyncIterator[str]:
        try:
            async for event in events:
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
        except Exception as exc:  # the stream must end with an event the client understands
            log.warning("voice turn failed: %s", type(exc).__name__)
            yield f"data: {json.dumps({'type': 'error', 'error': type(exc).__name__})}\n\n"

    return StreamingResponse(frames(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/voice/health")
async def health(request: Request) -> dict:
    return await voice_runtime(request).health()


@router.post("/voice/warmup")
async def warmup(request: Request) -> dict:
    """Start loading the ASR model in the background (first load ~40 s on CPU, longer than the UI proxy waits);
    the client polls `GET /voice/health` until `asr.loaded`."""
    runtime = voice_runtime(request)
    task = getattr(request.app.state, "voice_warmup", None)
    if task is not None and task.done():
        heard = task.result()
        if heard.error:  # failed: allow a new attempt
            request.app.state.voice_warmup = None
        return {"loading": False, "loaded": runtime.asr.loaded, "error": heard.error, "asr_ms": heard.asr_ms}
    if task is None and not runtime.asr.loaded:
        request.app.state.voice_warmup = asyncio.create_task(runtime.asr.warmup())
    return {"loading": not runtime.asr.loaded, "loaded": runtime.asr.loaded, "error": None}


@router.post("/calls/{session_id}/voice/pickup")
async def pickup(session_id: str, request: Request) -> StreamingResponse:
    """The agent picks up: one short line, spoken."""
    info = _open_call(request, session_id)
    return _sse(voice_runtime(request).say(session_id, "pickup", info.get("customer")))


@router.post("/calls/{session_id}/voice/turn")
async def voice_turn(session_id: str, request: Request) -> StreamingResponse:
    """One utterance (WAV body) → SSE events: transcript, say / audio pairs, turn, done (core/voice/runtime.py)."""
    info = _open_call(request, session_id)
    runtime = voice_runtime(request)
    agent = runtime.agent
    wav = await _utterance(request)
    lag = int(request.headers.get("x-speech-end-lag-ms") or 0)

    return _sse(runtime.turn(session_id, wav, customer=info.get("customer"), on_turn=make_on_turn(request, info, agent, session_id),
                             speech_end_lag_ms=max(0, min(lag, 10_000))))


def make_on_turn(conn: HTTPConnection, info: dict, agent, session_id: str):
    """Callback that stores each answered voice turn in the call registry (inbox / Trace see it)."""

    async def on_turn(text: str, reply: str, total_ms: int) -> dict:
        row = await _turn_row(agent, session_id, len(info["turns"]) + 1, text, reply, total_ms, _prices(conn))
        row["channel_mode"] = "voice"
        info["turns"].append(row)
        values = (await agent.graph.aget_state(agent._config(session_id))).values
        customer = _customer_public(values.get("customer"))
        if customer != info.get("customer"):  # identified mid-call: the UI refreshes the brief panel
            info["customer"], info["brief"] = customer, values.get("brief") or info.get("brief") or {}
            row["customer"], row["brief"] = customer, info["brief"]
        return row

    return on_turn


class BargeBody(BaseModel):
    heard: str = Field("", max_length=4000, description="agent text the customer had heard when they interrupted")


@router.post("/calls/{session_id}/voice/barge")
async def barge(session_id: str, body: BargeBody, request: Request) -> dict:
    """The customer interrupted the agent: stop speaking and keep only what was heard (core/voice/runtime.py)."""
    info = _open_call(request, session_id)
    out = await voice_runtime(request).barge(session_id, body.heard)
    if out["text"] and info["turns"]:  # the turn was already stored: the row says what was heard
        info["turns"][-1].update(agent_text=out["text"], interrupted=True)
    return out


@router.post("/calls/{session_id}/voice/interject")
async def interject(session_id: str, request: Request) -> dict:
    """An utterance while the agent is still working: queued for the next turn, with one fitted acknowledgement."""
    _open_call(request, session_id)
    return await voice_runtime(request).interject(session_id, await _utterance(request))
