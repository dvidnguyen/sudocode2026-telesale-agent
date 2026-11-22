from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping


_SUPPORTED_FORMATS = (
    ".3gp",
    ".aac",
    ".aif",
    ".aiff",
    ".amr",
    ".flac",
    ".m4a",
    ".m4b",
    ".mka",
    ".mkv",
    ".mov",
    ".mp3",
    ".mp4",
    ".oga",
    ".ogg",
    ".opus",
    ".wav",
    ".webm",
    ".wma",
)


@dataclass(frozen=True)
class ASRConfig:
    backend: str = "faster_whisper"
    model_name: str = "small"
    language: str = "vi"
    device: str = "cpu"
    compute_type: str = "int8"
    beam_size: int = 5
    vad_filter: bool = False
    # PhoWhisper: audio fed in 30 s windows. Whole long files made the model repeat and invent sentences
    # (docs/architecture/voice/asr-benchmark.md). 0 = no chunking.
    chunk_length_s: float = 30.0
    # PhoWhisper: cap on generated tokens (0 = model default). Short live utterances sometimes decode into a long
    # run of "....." that takes tens of seconds (core/voice); a cap keeps one utterance bounded.
    max_new_tokens: int = 0
    sample_rate: int = 16_000
    max_duration_seconds: float = 3_600
    max_file_size_bytes: int = 100 * 1024 * 1024
    supported_formats: tuple[str, ...] = _SUPPORTED_FORMATS

    def __post_init__(self) -> None:
        if self.backend not in {"faster_whisper", "phowhisper"}:
            raise ValueError("backend must be 'faster_whisper' or 'phowhisper'.")
        if not self.model_name.strip():
            raise ValueError("model_name must not be empty.")
        if not self.language.strip():
            raise ValueError("language must not be empty.")
        if self.device not in {"cpu", "cuda", "auto"}:
            raise ValueError("device must be 'cpu', 'cuda', or 'auto'.")
        if not self.compute_type.strip():
            raise ValueError("compute_type must not be empty.")
        if self.beam_size < 1:
            raise ValueError("beam_size must be greater than zero.")
        if self.sample_rate < 1 or self.max_duration_seconds <= 0 or self.max_file_size_bytes < 1:
            raise ValueError("Audio sample rate and limits must be greater than zero.")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ASRConfig:
        values = os.environ if environ is None else environ
        return cls(
            backend=values.get("ASR_BACKEND", "faster_whisper").lower().strip(),
            model_name=values.get("ASR_MODEL_NAME") or values.get("ASR_MODEL") or "small",
            language=values.get("ASR_LANGUAGE", "vi"),
            device=values.get("ASR_DEVICE", "cpu"),
            compute_type=values.get("ASR_COMPUTE_TYPE", "int8"),
            beam_size=_positive_int(values.get("ASR_BEAM_SIZE", "5"), "ASR_BEAM_SIZE"),
            vad_filter=_boolean(values.get("ASR_VAD_FILTER", "false"), "ASR_VAD_FILTER"),
            chunk_length_s=float(values.get("ASR_CHUNK_LENGTH_S", "30")),
            max_new_tokens=int(values.get("ASR_MAX_NEW_TOKENS", "0")),
            sample_rate=_positive_int(values.get("ASR_SAMPLE_RATE", "16000"), "ASR_SAMPLE_RATE"),
            max_duration_seconds=_positive_float(
                values.get("ASR_MAX_DURATION_SECONDS", "3600"),
                "ASR_MAX_DURATION_SECONDS",
            ),
            max_file_size_bytes=_positive_int(
                values.get("ASR_MAX_FILE_SIZE_BYTES", str(100 * 1024 * 1024)),
                "ASR_MAX_FILE_SIZE_BYTES",
            ),
        )


def _positive_int(value: str, name: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer.") from exc
    if parsed < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return parsed


def _positive_float(value: str, name: str) -> float:
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive number.") from exc
    if parsed <= 0:
        raise ValueError(f"{name} must be a positive number.")
    return parsed


def _boolean(value: str, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value.")
