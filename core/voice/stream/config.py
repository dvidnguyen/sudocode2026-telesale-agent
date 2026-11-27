"""Settings of the voice input layers (L0 audio in, L1 VAD, L2 endpointer), read from `VOICE_*` env variables.

Layer plan and the bench behind the defaults: docs/architecture/voice/voicestream/phan-tang.md.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

ROOT = Path(__file__).resolve().parents[3]


def _flag(v: str) -> bool:
    return v.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class StreamConfig:
    # L0: audio in. The ASR branch is always raw (DFN3 distorts speech, WER 15.8% → 22.6%); these touch the VAD branch.
    denoise: str = "dfn3"  # dfn3 | none
    vad_hpf: bool = False  # high-pass ~80 Hz before the VAD
    vad_agc: bool = False  # slow gain control before the VAD (lifts quiet sentence ends)
    # L1: VAD
    vad: str = "silero_gate"  # silero_gate | silero
    gate_db: float = 15.0  # silero_gate: frames quieter than the caller's own level by more than this are not speech
    # L2: endpointer
    endpointer: str = "silence"  # silence | dual_gate
    vad_threshold: float = 0.5  # Silero probability to start a turn (stays in speech above threshold - 0.15)
    start_frames: int = 2  # voiced 32 ms frames in a row that start a turn
    start_gate_db: float = 15.0  # dual_gate: gate while no turn is open (strict: noise must not open a turn)
    hold_gate_db: float = 25.0  # dual_gate: gate inside a turn (loose: quiet sentence ends keep the turn)
    preroll_ms: int = 300
    maybe_end_ms: int = 300  # silence that raises MaybeEnd (a place to start work early); the turn is still open
    silence_ms: int = 700
    early_asr: bool = True  # run the ASR at MaybeEnd; used if the caller stays silent
    min_speech_ms: int = 250
    max_speech_ms: int = 30_000
    asr_audio: str = "raw"  # raw | denoised: which audio Utterance.wav() gives the ASR
    dfn3_model: str = str(ROOT / "models" / "voice" / "denoise" / "dfn3_stream.onnx")
    vad_model: str = str(ROOT / "models" / "voice" / "vad" / "silero_vad.onnx")

    def __post_init__(self) -> None:
        bad = [f"{k}={v}" for k, v, ok in (("denoise", self.denoise, ("dfn3", "none")),
                                            ("vad", self.vad, ("silero_gate", "silero")),
                                            ("endpointer", self.endpointer, ("silence", "dual_gate")),
                                            ("asr_audio", self.asr_audio, ("raw", "denoised"))) if v not in ok]
        if bad:
            raise ValueError(f"unknown voice stream setting: {', '.join(bad)}")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> StreamConfig:
        env = os.environ if environ is None else environ
        d = cls()
        return cls(
            denoise=env.get("VOICE_DENOISE", d.denoise),
            vad_hpf=_flag(env.get("VOICE_VAD_HPF", str(d.vad_hpf))),
            vad_agc=_flag(env.get("VOICE_VAD_AGC", str(d.vad_agc))),
            vad=env.get("VOICE_VAD", d.vad),
            gate_db=float(env.get("VOICE_VAD_GATE_DB", d.gate_db)),
            endpointer=env.get("VOICE_ENDPOINTER", d.endpointer),
            vad_threshold=float(env.get("VOICE_VAD_THRESHOLD", d.vad_threshold)),
            start_gate_db=float(env.get("VOICE_START_GATE_DB", d.start_gate_db)),
            hold_gate_db=float(env.get("VOICE_HOLD_GATE_DB", d.hold_gate_db)),
            maybe_end_ms=int(env.get("VOICE_MAYBE_END_MS", d.maybe_end_ms)),
            silence_ms=int(env.get("VOICE_SILENCE_MS", d.silence_ms)),
            early_asr=_flag(env.get("VOICE_EARLY_ASR", str(d.early_asr))),
            min_speech_ms=int(env.get("VOICE_MIN_SPEECH_MS", d.min_speech_ms)),
            max_speech_ms=int(env.get("VOICE_MAX_SPEECH_MS", d.max_speech_ms)),
            asr_audio=env.get("VOICE_ASR_AUDIO", d.asr_audio),
            dfn3_model=env.get("VOICE_DENOISE_MODEL", d.dfn3_model),
            vad_model=env.get("VOICE_VAD_MODEL", d.vad_model),
        )
