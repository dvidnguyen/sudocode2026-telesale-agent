"""L1 VAD: is this 32 ms frame the caller's voice? Silero v5 probability + level relative to the caller's own speech.

No time rules here (start runs, silence counting, hysteresis): those belong to the endpointer (L2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from core.voice.stream.audio_in import SR, onnx_session
from core.voice.stream.config import StreamConfig

VAD_FRAME, VAD_CONTEXT = 512, 64  # Silero v5 at 16 kHz: 32 ms frames + 64 samples of context
FRAME_MS = VAD_FRAME * 1000 // SR


@dataclass(frozen=True)
class VadFrame:
    start: int  # 16 kHz sample index of the frame on the call timeline
    p: float  # Silero speech probability
    rms: float
    rel_db: float | None  # level vs the caller's learned speech level (0 = as loud, -20 = 20 dB quieter); None = not learned yet
    gated: bool  # passes the level gate at `gate_db` (always True for vad=silero)

    @property
    def end(self) -> int:
        return self.start + VAD_FRAME

    def within(self, gate_db: float) -> bool:
        """Passes a level gate of `gate_db` (used by endpointers with their own gates)."""
        return self.rel_db is None or self.rel_db >= -gate_db


class Silero:
    """Silero VAD v5: speech probability of each 512-sample 16 kHz frame."""

    def __init__(self, model: str) -> None:
        self.sess = onnx_session(model)
        self.state = np.zeros((2, 1, 128), np.float32)
        self.context = np.zeros(VAD_CONTEXT, np.float32)
        self.sr = np.array(SR, np.int64)

    def __call__(self, frame: np.ndarray) -> float:
        x = np.concatenate([self.context, frame])[None, :]
        out, self.state = self.sess.run(None, {"input": x, "state": self.state, "sr": self.sr})
        self.context = frame[-VAD_CONTEXT:]
        return float(out[0][0])


class Vad:
    """One call's L1: `push` clean 16 kHz samples, get one VadFrame per complete 32 ms frame."""

    def __init__(self, config: StreamConfig) -> None:
        self.cfg = config
        self.silero = Silero(config.vad_model)
        self.level: float | None = None  # caller's speech RMS, learned from confident frames
        self._buf = np.zeros(0, np.float32)
        self._at = 0  # sample index of `_buf[0]`

    def push(self, clean: np.ndarray) -> list[VadFrame]:
        self._buf = np.concatenate([self._buf, clean])
        out = []
        while len(self._buf) >= VAD_FRAME:
            frame, self._buf = self._buf[:VAD_FRAME], self._buf[VAD_FRAME:]
            out.append(self._frame(frame))
            self._at += VAD_FRAME
        return out

    def _frame(self, frame: np.ndarray) -> VadFrame:
        p = self.silero(frame)
        r = float(np.sqrt(np.mean(frame ** 2)))
        if p >= 0.8 and r > 1e-4 and (self.level is None or r > self.level * 0.5):
            self.level = r if self.level is None else max(self.level * 0.995, 0.9 * self.level + 0.1 * r)
        rel = None if self.level is None else 20 * math.log10(max(r, 1e-9) / self.level)
        gated = self.cfg.vad != "silero_gate" or rel is None or rel >= -self.cfg.gate_db
        return VadFrame(self._at, p, r, rel, gated)
