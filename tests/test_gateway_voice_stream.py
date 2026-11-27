"""`WS /calls/{id}/voice/stream`: the server cuts the caller's streamed audio into turns (core/voice/stream) and runs
each through the voice runtime. The runtime is faked (no ASR / TTS); the input layers are real (ONNX models)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np
import pytest
from starlette.websockets import WebSocketDisconnect

from core.voice.stream import StreamConfig
from core.voice.stream.tests.test_layers import ASR_DIR, _customer_stream
from tests.test_gateway_calls import client  # noqa: F401 (fixture)

needs_models = pytest.mark.skipif(
    not all(Path(p).exists() for p in (StreamConfig().dfn3_model, StreamConfig().vad_model)), reason="voice ONNX models missing")


class FakeRuntime:
    """Stands in for VoiceRuntime: every turn hears "alo" and answers one line."""

    def __init__(self) -> None:
        self.agent = None
        self._calls: dict = {}
        self.turns: list[int] = []
        self.early_runs = self.early_used = 0

    def listen_early(self, wav):
        self.early_runs += 1
        return asyncio.create_task(asyncio.sleep(0, len(wav)))

    async def turn(self, session_id, wav, *, customer=None, on_turn=None, speech_end_lag_ms=0, early=None):
        self.turns.append(len(wav))
        self.early_used += early is not None
        yield {"type": "transcript", "text": "alo", "asr_ms": 1, "audio_s": 1.0}
        yield {"type": "say", "text": "Dạ em nghe ạ.", "kind": "agent"}
        yield {"type": "done", "latency": {"speech_end_lag_ms": speech_end_lag_ms}}

    async def interject(self, session_id, wav):
        return {"queued": False, "text": "", "ack": None}


def test_unknown_call_is_refused(client):  # noqa: F811
    with pytest.raises(WebSocketDisconnect) as exc:
        with client.websocket_connect("/calls/nope/voice/stream") as ws:
            ws.receive_text()
    assert exc.value.code == 4404


@needs_models
@pytest.mark.skipif(not (ASR_DIR / "manifest.jsonl").exists(), reason="team audio not present")
def test_streamed_turns_come_back_as_turn_events(client):  # noqa: F811
    sid = client.post("/calls", json={"identity": {"phone": "0984726714"}}).json()["session_id"]
    fake = client.app.state.voice = FakeRuntime()
    x, n_turns = _customer_stream()
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    events = []
    with client.websocket_connect(f"/calls/{sid}/voice/stream?sr=16000") as ws:
        for i in range(0, len(pcm), 640 * 5):  # 100 ms frames
            ws.send_bytes(pcm[i: i + 640 * 5])
        ws.send_bytes(np.zeros(16000, "<i2").tobytes())  # 1 s of silence closes the last turn
        while sum(e["type"] == "turn_end" for e in events) < n_turns:
            events.append(json.loads(ws.receive_text()))
    kinds = [e["type"] for e in events]
    assert kinds.count("speech_start") >= n_turns
    assert kinds.count("turn_start") == n_turns and len(fake.turns) == n_turns
    starts = [e for e in events if e["type"] == "turn_start"]
    assert all(e["lag_ms"] >= 700 for e in starts)  # at least the silence that closed the turn
    assert fake.early_used >= 1 and fake.early_runs >= fake.early_used  # transcripts started before the close
    assert {e["turn"] for e in events if e["type"] == "transcript"} == {e["turn"] for e in starts}
