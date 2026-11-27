"""L5 recording: one call as a stereo WAV (left = caller, raw; right = agent, as played) + a JSONL log of turn events.

Off unless `VOICE_RECORD=true`. Caller audio is personal data: recordings go under `VOICE_RECORD_DIR`
(default data/voice_calls/, git-ignored) and must be deleted with the customer's other data.
"""

from __future__ import annotations

import json
import os
import wave
from pathlib import Path

import numpy as np

from core.voice.stream.audio_in import SR, Resampler, as_float
from core.voice.stream.config import ROOT


def recording_enabled(environ: dict | None = None) -> bool:
    env = os.environ if environ is None else environ
    return env.get("VOICE_RECORD", "").strip().lower() in {"1", "true", "yes", "on"}


def record_dir(environ: dict | None = None) -> Path:
    env = os.environ if environ is None else environ
    return Path(env.get("VOICE_RECORD_DIR", str(ROOT / "data" / "voice_calls")))


class CallRecorder:
    """Builds both channels on one 16 kHz call timeline (sample 0 = start of the call)."""

    def __init__(self) -> None:
        self.caller = np.zeros(0, np.float32)
        self.agent = np.zeros(0, np.float32)
        self.events: list[dict] = []
        self._resamplers: dict[int, Resampler] = {}

    def add_caller(self, samples16: np.ndarray) -> None:
        """Caller audio as it arrives (already 16 kHz, e.g. L0's raw branch); appended to the caller channel."""
        self.caller = np.concatenate([self.caller, np.asarray(samples16, np.float32)])

    def add_agent(self, pcm: bytes | np.ndarray, sample_rate: int, at_s: float) -> None:
        """Agent audio placed where it was heard (`at_s`, call time); overlapping audio is mixed."""
        x = as_float(pcm)
        if sample_rate != SR:
            from scipy.signal import resample_poly

            x = resample_poly(x, SR, sample_rate).astype(np.float32)
        a = int(at_s * SR)
        if len(self.agent) < a + len(x):
            self.agent = np.concatenate([self.agent, np.zeros(a + len(x) - len(self.agent), np.float32)])
        self.agent[a: a + len(x)] += x

    def event(self, kind: str, at_s: float, **data) -> None:
        self.events.append({"t": round(at_s, 3), "kind": kind, **data})

    def stereo(self) -> np.ndarray:
        n = max(len(self.caller), len(self.agent))
        out = np.zeros((n, 2), np.float32)
        out[: len(self.caller), 0] = self.caller
        out[: len(self.agent), 1] = self.agent
        return out

    def save(self, directory: Path, name: str) -> tuple[Path, Path]:
        directory.mkdir(parents=True, exist_ok=True)
        wav_path, log_path = directory / f"{name}.wav", directory / f"{name}.events.jsonl"
        with wave.open(str(wav_path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((np.clip(self.stereo(), -1, 1) * 32767).astype("<i2").tobytes())
        log_path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in self.events), encoding="utf-8")
        return wav_path, log_path


def read_stereo(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """(caller, agent) channels of a recording, 16 kHz float."""
    with wave.open(str(path)) as w:
        if w.getnchannels() != 2 or w.getframerate() != SR:
            raise ValueError(f"{path}: expected 16 kHz stereo")
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32).reshape(-1, 2) / 32768
    return x[:, 0].copy(), x[:, 1].copy()
