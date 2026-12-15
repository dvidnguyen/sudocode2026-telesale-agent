"""`WS /calls/{id}/voice/stream`: a voice call whose turns are cut on the server (core/voice/stream: DFN3 + Silero +
endpointer), for testing the layered voice input (docs/architecture/voice/voicestream/phan-tang.md, P4).

No AI logic here. Client → server: binary frames = caller PCM16 mono at `?sr=` (default 16000); text frames =
`{"type": "reset"}` (drop anything half-heard, sent when the mic reopens after the agent spoke). Server → client:
`speech_start`, `maybe_end`, `turn_start {turn, lag_ms}`, the events of `VoiceRuntime.turn` tagged with `turn`,
`turn_end {turn}`, `interject {queued, text, ack}`, `error`. Pickup, barge-in and hang-up stay on the HTTP routes.
With `VOICE_RECORD=true` the call is saved as stereo WAV + event log + L5 metrics when the socket closes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time

import numpy as np
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from core.voice.stream import MaybeEnd, SpeechStart, StreamConfig, StreamSession, Utterance
from core.voice.stream.recorder import CallRecorder, recording_enabled
from gateway.deps import ACCESS_COOKIE, auth_required
from gateway.voice_routes import _open_call, make_on_turn, voice_runtime

log = logging.getLogger(__name__)
router = APIRouter(tags=["voice"])


def _authorized(ws: WebSocket) -> bool:
    if not auth_required():
        return True
    try:
        ws.app.state.auth.authenticate(ws.cookies.get(ACCESS_COOKIE, ""))
        return True
    except Exception:
        return False


@router.websocket("/calls/{session_id}/voice/stream")
async def voice_stream(ws: WebSocket, session_id: str, sr: int = 16000) -> None:
    if not _authorized(ws):
        await ws.close(code=4401)
        return
    await stream_authorized(ws, session_id, sr)


async def stream_authorized(ws: WebSocket, session_id: str, sr: int) -> None:
    """PCM loop after cookie auth (Docker) or IAM and active call binding (AgentCore)."""
    try:
        info = _open_call(ws, session_id)
        runtime = voice_runtime(ws)
    except HTTPException as exc:
        await ws.close(code=4404 if exc.status_code == 404 else 4409)
        return
    if sr not in (8000, 16000, 24000, 48000):
        await ws.close(code=4400)
        return
    await ws.accept()
    session = await asyncio.to_thread(StreamSession, StreamConfig.from_env(), sr)
    recorder = CallRecorder() if recording_enabled() else None
    send_lock = asyncio.Lock()
    turns: list[asyncio.Task] = []
    n = 0
    early: tuple[float, asyncio.Task] | None = None  # (last voiced second, transcript so far)

    async def send(event: dict) -> None:
        async with send_lock:
            await ws.send_text(json.dumps(event, ensure_ascii=False))

    async def run_turn(k: int, wav: bytes, lag_ms: int, heard: asyncio.Task | None) -> None:
        await send({"type": "turn_start", "turn": k, "lag_ms": lag_ms})
        try:
            async for event in runtime.turn(session_id, wav, customer=info.get("customer"),
                                            on_turn=make_on_turn(ws, info, runtime.agent, session_id),
                                            speech_end_lag_ms=lag_ms, early=heard):
                if recorder is not None and event.get("type") == "audio":
                    recorder.add_agent(_b64(event["pcm"]), event["sr"], at_s=session.time_s)
                await send({**event, "turn": k})
        except Exception as exc:  # the client must always see the turn end
            log.warning("voice stream turn failed: %s", type(exc).__name__)
            await send({"type": "error", "error": type(exc).__name__, "turn": k})
        finally:
            await send({"type": "turn_end", "turn": k})

    def agent_busy() -> bool:
        """A turn is still being answered: what the caller says now is queued into it."""
        call = runtime._calls.get(session_id)
        barged = call is not None and call.active is not None and call.active.barged is not None
        return any(not t.done() for t in turns) and not barged

    def on_maybe_end(e: MaybeEnd) -> None:
        nonlocal early
        running = early is not None and not early[1].done()  # one early transcript at a time on the shared model
        if session.cfg.early_asr and e.partial is not None and not running and not agent_busy():
            early = (e.partial.last_voiced_s, runtime.listen_early(e.partial.wav()))

    async def on_utterance(u: Utterance, closed_at: float) -> None:
        nonlocal n
        wav = u.wav()
        lag_ms = round((u.end_s - u.last_voiced_s) * 1000 + (time.perf_counter() - closed_at) * 1000)
        # the early transcript counts only if nothing was voiced after it
        heard = early[1] if early is not None and early[0] == u.last_voiced_s else None
        if agent_busy():  # the agent is still working: queue it into the running turn
            r = await runtime.interject(session_id, wav)
            await send({"type": "interject", **r})
            if r["queued"] or not r["text"]:
                return
        n += 1
        turns.append(asyncio.create_task(run_turn(n, wav, lag_ms, heard)))

    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if msg.get("text"):
                if json.loads(msg["text"]).get("type") == "reset":
                    session.reset()
                    early = None
                continue
            data = msg.get("bytes")
            if not data:
                continue
            events = await asyncio.to_thread(session.push, data)
            closed_at = time.perf_counter()
            if recorder is not None:
                recorder.add_caller(session.last_raw)
            for e in events:
                if isinstance(e, SpeechStart):
                    await send({"type": "speech_start", "at_s": round(e.at_s, 3)})
                    _log(recorder, "speech_start", e.at_s)
                elif isinstance(e, MaybeEnd):
                    on_maybe_end(e)
                    await send({"type": "maybe_end", "at_s": round(e.at_s, 3)})
                elif isinstance(e, Utterance):
                    _log(recorder, "end_of_turn", e.end_s, last_voiced=round(e.last_voiced_s, 3), voiced_ms=e.voiced_ms)
                    await on_utterance(e, closed_at)
    except WebSocketDisconnect:
        pass
    finally:
        for t in turns:
            if not t.done():
                await asyncio.wait({t}, timeout=30)  # let a running turn store itself; its sends fail silently
        if recorder is not None and len(recorder.caller):
            asyncio.get_running_loop().run_in_executor(None, _save, recorder, session_id)


def _b64(s: str) -> bytes:
    import base64

    return base64.b64decode(s)


def _log(recorder: CallRecorder | None, kind: str, at_s: float, **data) -> None:
    if recorder is not None:
        recorder.event(kind, at_s, **data)


def _save(recorder: CallRecorder, session_id: str) -> None:
    """Stereo WAV + events + L5 metrics of the call (runs after the socket closed)."""
    from core.voice.stream.metrics import call_metrics

    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{session_id[:8]}"
    from tempfile import TemporaryDirectory
    from pathlib import Path
    from adapters.factory import storage

    store = storage("RECORDING")
    with TemporaryDirectory() as tmp:
        wav, events = recorder.save(Path(tmp), name)
        for path in (wav, events):
            store.write_bytes(path.name, path.read_bytes())
    stereo = recorder.stereo()
    m = call_metrics(np.ascontiguousarray(stereo[:, 0]), np.ascontiguousarray(stereo[:, 1]))
    store.write_bytes(f"{name}.metrics.json", json.dumps(m, ensure_ascii=False, indent=1).encode())
    log.info("voice call recorded: %s", name)
