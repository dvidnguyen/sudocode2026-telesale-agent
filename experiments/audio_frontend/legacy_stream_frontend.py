"""LEGACY (was core/voice/frontend.py, replaced by core/voice/stream; kept only for the T0 check in bench_stream.py). Server-side audio front-end for one call: denoise (DeepFilterNet3, streaming) → VAD (Silero + level gate) → utterances.

Feed it the caller's audio as it arrives (any of 8 / 16 / 48 kHz, PCM16 bytes or float32) and it returns events:
`SpeechStart` when the customer starts talking and `Utterance` when their turn ends (silence), with both the raw and the
denoised 16 kHz audio of that turn, so the ASR can be given either (`asr_audio`). Turn rules are the browser's
(ui/lib/voice/mic.ts): preroll, silence that ends the turn, min / max length. Bench and choice of settings:
docs/eval/reports/2026-11-26/audio-frontend-2026-11-26.md.

Models (onnxruntime, CPU, one thread each): models/voice/denoise/dfn3_stream.onnx (torchDF streaming export of
DeepFilterNet3, 10 ms frames at 48 kHz, 30 ms delay) and models/voice/vad/silero_vad.onnx (Silero VAD v5).
"""

from __future__ import annotations

import io
import os
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

import numpy as np

ROOT = Path(__file__).resolve().parents[2]  # repo root (experiments/audio_frontend/../..)
SR = 16_000  # VAD / ASR rate
DF_SR, DF_HOP, DF_STATES = 48_000, 480, 45_304
DF_DELAY = 480  # samples at 16 kHz the denoiser lags its input (3 hops)
VAD_FRAME, VAD_CONTEXT = 512, 64  # Silero v5 at 16 kHz: 32 ms frames + 64 samples of context
FRAME_MS = VAD_FRAME * 1000 // SR


@dataclass(frozen=True)
class FrontendConfig:
    denoise: str = "dfn3"  # dfn3 | none
    vad: str = "silero_gate"  # silero_gate | silero
    vad_threshold: float = 0.5  # Silero speech probability to start a turn (stays in speech above threshold - 0.15)
    gate_db: float = 15.0  # silero_gate: frames quieter than the caller's own level by more than this are not speech
    start_frames: int = 2  # voiced 32 ms frames in a row that start a turn
    preroll_ms: int = 300
    silence_ms: int = 700
    min_speech_ms: int = 250
    max_speech_ms: int = 30_000
    asr_audio: str = "raw"  # raw | denoised: which audio Utterance.wav() gives the ASR
    dfn3_model: str = str(ROOT / "models" / "voice" / "denoise" / "dfn3_stream.onnx")
    vad_model: str = str(ROOT / "models" / "voice" / "vad" / "silero_vad.onnx")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> FrontendConfig:
        env = os.environ if environ is None else environ
        d = cls()
        return cls(
            denoise=env.get("VOICE_DENOISE", d.denoise),
            vad=env.get("VOICE_VAD", d.vad),
            vad_threshold=float(env.get("VOICE_VAD_THRESHOLD", d.vad_threshold)),
            gate_db=float(env.get("VOICE_VAD_GATE_DB", d.gate_db)),
            silence_ms=int(env.get("VOICE_SILENCE_MS", d.silence_ms)),
            min_speech_ms=int(env.get("VOICE_MIN_SPEECH_MS", d.min_speech_ms)),
            max_speech_ms=int(env.get("VOICE_MAX_SPEECH_MS", d.max_speech_ms)),
            asr_audio=env.get("VOICE_ASR_AUDIO", d.asr_audio),
            dfn3_model=env.get("VOICE_DENOISE_MODEL", d.dfn3_model),
            vad_model=env.get("VOICE_VAD_MODEL", d.vad_model),
        )


@dataclass
class SpeechStart:
    at_s: float  # stream time of the first voiced frame


@dataclass
class Utterance:
    raw: np.ndarray  # 16 kHz float32, preroll included
    denoised: np.ndarray  # same span after the denoiser (== raw when denoise is off)
    start_s: float
    end_s: float  # stream time the turn was closed (last voiced frame + silence)
    voiced_ms: int
    hit_max: bool  # closed by max_speech_ms, not by silence
    asr_audio: str = "raw"

    def wav(self, which: str | None = None) -> bytes:
        """16 kHz mono PCM16 WAV of the audio meant for the ASR (or `which`: raw | denoised)."""
        return to_wav(self.denoised if (which or self.asr_audio) == "denoised" else self.raw)


def to_wav(x: np.ndarray, rate: int = SR) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


# ---------------------------------------------------------------- building blocks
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


def _session(path: str):
    import onnxruntime as ort

    if not Path(path).exists():
        raise FileNotFoundError(f"{path}: audio front-end model missing (see core/voice/README or the frontend report)")
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = opts.inter_op_num_threads = 1
    return ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])


class DeepFilter:
    """DeepFilterNet3, streaming: 480 samples at 48 kHz in, 480 out (30 ms behind)."""

    def __init__(self, model: str) -> None:
        self.sess = _session(model)
        self.states = np.zeros(DF_STATES, np.float32)
        self.lim = np.array(0.0, np.float32)  # 0 = no attenuation limit

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        out, self.states, _ = self.sess.run(None, {"input_frame": frame, "states": self.states, "atten_lim_db": self.lim})
        return out


class Silero:
    """Silero VAD v5: speech probability of each 512-sample 16 kHz frame."""

    def __init__(self, model: str) -> None:
        self.sess = _session(model)
        self.state = np.zeros((2, 1, 128), np.float32)
        self.context = np.zeros(VAD_CONTEXT, np.float32)
        self.sr = np.array(SR, np.int64)

    def __call__(self, frame: np.ndarray) -> float:
        x = np.concatenate([self.context, frame])[None, :]
        out, self.state = self.sess.run(None, {"input": x, "state": self.state, "sr": self.sr})
        self.context = frame[-VAD_CONTEXT:]
        return float(out[0][0])


# ---------------------------------------------------------------- the front-end
@dataclass
class _Turn:
    speaking: bool = False
    run: int = 0
    silent_ms: int = 0
    speech_ms: int = 0
    begin: int = 0  # 16 kHz sample index (aligned timeline) where the utterance starts, preroll included
    level: float | None = None  # caller's speech level (RMS), learned from confident frames
    events: list = field(default_factory=list)


class StreamFrontend:
    """One call's input: push audio, get SpeechStart / Utterance events. Not thread-safe; one instance per call."""

    def __init__(self, config: FrontendConfig | None = None, sample_rate: int = SR) -> None:
        self.cfg = config or FrontendConfig.from_env()
        if self.cfg.denoise not in ("dfn3", "none") or self.cfg.vad not in ("silero_gate", "silero"):
            raise ValueError(f"unknown front-end setting: denoise={self.cfg.denoise} vad={self.cfg.vad}")
        self.rate = sample_rate
        self.denoise = self.cfg.denoise == "dfn3"
        self.vad = Silero(self.cfg.vad_model)
        if self.denoise:
            self.df = DeepFilter(self.cfg.dfn3_model)
            self.to48, self.from48 = Resampler(sample_rate, DF_SR), Resampler(DF_SR, SR)
            self._in48 = np.zeros(0, np.float32)
        self.to16 = Resampler(sample_rate, SR)
        # The denoised path lags the raw one; raw is delayed by the difference so both share one timeline.
        lag = (DF_DELAY + round(self.to48.delay / 3 + self.from48.delay) - round(self.to16.delay)) if self.denoise else 0
        self._raw_lag = max(0, lag)
        self._raw = np.zeros(0, np.float32)  # aligned raw 16 kHz, from sample `_base`
        self._den = np.zeros(0, np.float32)  # denoised 16 kHz, from sample `_base`
        self._base = 0
        self._vad_at = 0  # next sample index the VAD reads
        self._t = _Turn()
        self._raw_pending = np.zeros(self._raw_lag, np.float32)

    # -- input
    def push(self, pcm: bytes | np.ndarray) -> list[SpeechStart | Utterance]:
        x = np.frombuffer(pcm, "<i2").astype(np.float32) / 32768 if isinstance(pcm, (bytes, bytearray)) else np.asarray(pcm, np.float32)
        raw16 = self.to16(x)
        self._raw_pending = np.concatenate([self._raw_pending, raw16])
        if self.denoise:
            self._in48 = np.concatenate([self._in48, self.to48(x)])
            n = len(self._in48) // DF_HOP * DF_HOP
            if n:
                out = np.concatenate([self.df(self._in48[i: i + DF_HOP]) for i in range(0, n, DF_HOP)])
                self._in48 = self._in48[n:]
                self._den = np.concatenate([self._den, self.from48(out)])
        else:
            self._den = np.concatenate([self._den, raw16])
        # raw follows the denoised timeline: release as many raw samples as denoised ones exist
        need = self._base + len(self._den) - (self._base + len(self._raw))
        if need > 0:
            take = min(need, len(self._raw_pending))
            self._raw = np.concatenate([self._raw, self._raw_pending[:take]])
            self._raw_pending = self._raw_pending[take:]
        return self._run_vad()

    def flush(self) -> list[SpeechStart | Utterance]:
        """End of the call (or of listening): close a turn still open."""
        t = self._t
        if t.speaking and t.speech_ms - t.silent_ms >= self.cfg.min_speech_ms:
            self._emit(self._vad_at, hit_max=False)
        out, t.events = t.events, []
        self.reset()
        return out

    def reset(self) -> None:
        """Drop anything half-heard (the agent started speaking, half-duplex). Models keep their state."""
        level = self._t.level
        self._t = _Turn(level=level)

    # -- VAD
    def _run_vad(self) -> list[SpeechStart | Utterance]:
        cfg, t = self.cfg, self._t
        end = self._base + len(self._den)
        while self._vad_at + VAD_FRAME <= end:
            a = self._vad_at - self._base
            frame = self._den[a: a + VAD_FRAME]
            p = self.vad(frame)
            r = float(np.sqrt(np.mean(frame ** 2)))
            if cfg.vad == "silero_gate":
                if p >= 0.8 and r > 1e-4 and (t.level is None or r > t.level * 0.5):
                    t.level = r if t.level is None else max(t.level * 0.995, 0.9 * t.level + 0.1 * r)
                gate = t.level is None or r >= t.level * 10 ** (-cfg.gate_db / 20)
            else:
                gate = True
            voiced = gate and p >= (cfg.vad_threshold - 0.15 if t.speaking else cfg.vad_threshold)
            self._vad_at += VAD_FRAME
            if not t.speaking:
                t.run = t.run + 1 if voiced else 0
                if t.run >= cfg.start_frames:
                    t.speaking, t.speech_ms, t.silent_ms = True, t.run * FRAME_MS, 0
                    first = self._vad_at - t.run * VAD_FRAME
                    t.begin = max(self._base, first - cfg.preroll_ms * SR // 1000)
                    t.events.append(SpeechStart(at_s=first / SR))
                continue
            t.speech_ms += FRAME_MS
            t.silent_ms = 0 if voiced else t.silent_ms + FRAME_MS
            if t.silent_ms >= cfg.silence_ms or t.speech_ms >= cfg.max_speech_ms:
                hit = t.speech_ms >= cfg.max_speech_ms
                if t.speech_ms - t.silent_ms >= cfg.min_speech_ms:
                    self._emit(self._vad_at, hit_max=hit)
                t.speaking, t.run = False, 0
        self._trim()
        out, t.events = t.events, []
        return out

    def _emit(self, stop: int, hit_max: bool) -> None:
        t = self._t
        a, b = t.begin - self._base, min(stop, self._base + len(self._raw)) - self._base
        t.events.append(Utterance(raw=self._raw[a:b].copy(), denoised=self._den[a:b].copy(), start_s=t.begin / SR,
                                  end_s=stop / SR, voiced_ms=t.speech_ms - t.silent_ms, hit_max=hit_max,
                                  asr_audio=self.cfg.asr_audio))

    def _trim(self) -> None:
        """Keep only what an open turn (or the next preroll) can still need."""
        keep_from = self._t.begin if self._t.speaking else self._vad_at - self.cfg.preroll_ms * SR // 1000
        cut = max(0, min(keep_from, self._base + len(self._raw)) - self._base)
        if cut > SR:  # trim in ≥ 1 s steps
            self._raw, self._den, self._base = self._raw[cut:], self._den[cut:], self._base + cut
