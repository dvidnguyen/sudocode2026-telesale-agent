"""L0 audio in: caller audio at any rate → two aligned 16 kHz branches, `raw` for the ASR and `clean` for the VAD.

VAD branch: resample → [high-pass] → DFN3 (streaming ONNX, 10 ms frames at 48 kHz, 30 ms delay) → [AGC].
ASR branch: resample only, delayed to stay sample-aligned with the VAD branch.
"""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np

from core.voice.stream.config import StreamConfig

SR = 16_000  # VAD / ASR rate
DF_SR, DF_HOP, DF_STATES = 48_000, 480, 45_304
DF_DELAY = 480  # samples at 16 kHz the denoiser lags its input (3 hops)


def to_wav(x: np.ndarray, rate: int = SR) -> bytes:
    """Mono float [-1, 1] → PCM16 WAV bytes."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def as_float(pcm: bytes | np.ndarray) -> np.ndarray:
    """PCM16 bytes or a float array → float32 samples."""
    if isinstance(pcm, (bytes, bytearray)):
        return np.frombuffer(pcm, "<i2").astype(np.float32) / 32768
    return np.asarray(pcm, np.float32)


def onnx_session(path: str):
    import onnxruntime as ort

    if not Path(path).exists():
        raise FileNotFoundError(f"{path}: voice model missing (docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md)")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    return ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])


class Resampler:
    """Streaming integer-ratio resampler (up / down), linear-phase FIR with carried filter state."""

    def __init__(self, src: int, dst: int, taps_per_phase: int = 16) -> None:
        from math import gcd

        from scipy.signal import firwin, lfilter_zi

        g = gcd(src, dst)
        self.up, self.down = dst // g, src // g
        self.passthrough = self.up == self.down == 1
        if self.passthrough:
            self.delay = 0
            return
        n = taps_per_phase * max(self.up, self.down) | 1
        self.h = (firwin(n, 0.95 / max(self.up, self.down)) * self.up).astype(np.float64)
        self.zi = lfilter_zi(self.h, [1.0]) * 0.0
        self.phase = 0  # position in the upsampled stream, modulo `down`
        self.delay = (n - 1) // 2 / self.up * self.up / self.down  # group delay in output samples

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if self.passthrough or not len(x):
            return x.astype(np.float32)
        from scipy.signal import lfilter

        z = np.zeros(len(x) * self.up)
        z[:: self.up] = x
        y, self.zi = lfilter(self.h, [1.0], z, zi=self.zi)
        out = y[(-self.phase) % self.down:: self.down]
        self.phase = (self.phase + len(z)) % self.down
        return out.astype(np.float32)


class DeepFilter:
    """DeepFilterNet3, streaming: 480 samples at 48 kHz in, 480 out (30 ms behind)."""

    def __init__(self, model: str) -> None:
        self.sess = onnx_session(model)
        self.states = np.zeros(DF_STATES, np.float32)
        self.lim = np.array(0.0, np.float32)  # 0 = no attenuation limit

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        out, self.states, _ = self.sess.run(None, {"input_frame": frame, "states": self.states, "atten_lim_db": self.lim})
        return out


class HighPass:
    """2nd-order Butterworth high-pass at 16 kHz, streaming (hum, desk thumps, wind rumble)."""

    def __init__(self, cutoff_hz: float = 80.0) -> None:
        from scipy.signal import butter, sosfilt_zi

        self.sos = butter(2, cutoff_hz, "highpass", fs=SR, output="sos")
        self.zi = sosfilt_zi(self.sos) * 0.0

    def __call__(self, x: np.ndarray) -> np.ndarray:
        if not len(x):
            return x
        from scipy.signal import sosfilt

        y, self.zi = sosfilt(self.sos, x, zi=self.zi)
        return y.astype(np.float32)


class Agc:
    """Slow gain control: 10 ms blocks pulled towards a target RMS, gain follows loud blocks only (pauses keep it)."""

    def __init__(self, target_rms: float = 0.1, max_gain: float = 10.0, floor_rms: float = 1e-3) -> None:
        self.target, self.max_gain, self.floor = target_rms, max_gain, floor_rms
        self.gain = 1.0
        self.level: float | None = None
        self._tail = np.zeros(0, np.float32)

    def __call__(self, x: np.ndarray) -> np.ndarray:
        x = np.concatenate([self._tail, x])
        n = len(x) // 160 * 160
        out = np.empty(n, np.float32)
        for i in range(0, n, 160):
            b = x[i: i + 160]
            r = float(np.sqrt(np.mean(b ** 2)))
            if r > self.floor and (self.level is None or r > 0.3 * self.level):  # loud-ish block: fast up, ~1 s down
                self.level = r if self.level is None or r > self.level else 0.99 * self.level + 0.01 * r
            want = 1.0 if self.level is None else min(self.max_gain, self.target / max(self.level, 1e-6))
            self.gain += 0.05 * (want - self.gain)
            out[i: i + 160] = np.clip(b * self.gain, -1, 1)
        self._tail = x[n:]
        return out


class AudioIn:
    """One call's L0: `push` returns the new (raw, clean) samples, equal length, on one 16 kHz timeline."""

    def __init__(self, config: StreamConfig, sample_rate: int = SR) -> None:
        self.cfg = config
        self.denoise = config.denoise == "dfn3"
        self.to16 = Resampler(sample_rate, SR)
        self.hpf = HighPass() if config.vad_hpf else None
        self.agc = Agc() if config.vad_agc else None
        if self.denoise:
            self.df = DeepFilter(config.dfn3_model)
            self.to48, self.from48 = Resampler(SR, DF_SR), Resampler(DF_SR, SR)
            self._in48 = np.zeros(0, np.float32)
        lag = DF_DELAY + round(self.to48.delay / 3 + self.from48.delay) if self.denoise else 0
        self._raw_pending = np.zeros(max(0, lag), np.float32)  # raw waits for the clean branch to catch up
        self._agc_lag = np.zeros(0, np.float32)

    def push(self, pcm: bytes | np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        raw16 = self.to16(as_float(pcm))
        self._raw_pending = np.concatenate([self._raw_pending, raw16])
        v = self.hpf(raw16) if self.hpf else raw16
        if self.denoise:
            self._in48 = np.concatenate([self._in48, self.to48(v)])
            n = len(self._in48) // DF_HOP * DF_HOP
            out = np.concatenate([self.df(self._in48[i: i + DF_HOP]) for i in range(0, n, DF_HOP)]) if n else np.zeros(0, np.float32)
            self._in48 = self._in48[n:]
            clean = self.from48(out)
        else:
            clean = v
        if self.agc:  # AGC works in 10 ms blocks: hold back the remainder so both branches stay equal length
            clean = self.agc(clean)
        take = min(len(clean), len(self._raw_pending))
        raw, self._raw_pending = self._raw_pending[:take], self._raw_pending[take:]
        return raw, clean[:take]
