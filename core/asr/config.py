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

ASR_MODELS: dict[str, dict[str, str]] = {
    "whisper_turbo": {
        "model_id": "openai/whisper-large-v3-turbo",
        "backend": "transformers",
    },
}


@dataclass(frozen=True)
class ASRConfig:
    backend: str = "whisper_turbo"
    model_name: str = "openai/whisper-large-v3-turbo"
    language: str = "vi"
    device: str = "cuda"
    compute_type: str = "float16"
    beam_size: int = 1
    vad_filter: bool = False
    # whisper_cpp backend: server address; encoder context for clips up to 14 s (0 = full, 768 = faster, less accurate).
    cpp_url: str = "http://127.0.0.1:8012"
    cpp_audio_ctx: int = 0
    # Audio fed in 30 s windows with stride (whole long files made Whisper repeat and invent sentences). 0 = no chunking.
    chunk_length_s: float = 30.0
    stride_length_s: float = 4.0
    # Cap on generated tokens (0 = model default). Short live utterances cap keeps utterance bounded.
    max_new_tokens: int = 0
    sample_rate: int = 16_000
    max_duration_seconds: float = 3_600
    max_file_size_bytes: int = 100 * 1024 * 1024
    supported_formats: tuple[str, ...] = _SUPPORTED_FORMATS

    # Domain prompt configuration
    prompt_enabled: bool = False
    prompt_strategy: str = "domain_aware"  # "domain_aware", "custom", "product_specific"
    custom_prompt: str = ""
    max_prompt_terms: int = 30
    max_prompt_tokens: int = 100
    include_brands: bool = True
    include_products: bool = True
    include_technical_terms: bool = True
    condition_on_previous_text: bool = True

    def __post_init__(self) -> None:
        # faster_whisper only for the legacy FasterWhisperTranscriber class; get_transcriber() refuses it.
        if self.backend not in {"whisper_turbo", "whisper_cpp", "transformers", "faster_whisper"}:
            raise ValueError(f"backend must be 'whisper_turbo' or 'whisper_cpp', got '{self.backend}'.")
        if not self.model_name.strip():
            raise ValueError("model_name must not be empty.")
        if not self.language.strip():
            raise ValueError("language must not be empty.")
        if self.device not in {"cpu", "cuda", "auto"} and not self.device.startswith("cuda:"):
            raise ValueError("device must be 'cpu', 'cuda', 'cuda:<index>', or 'auto'.")
        if not self.compute_type.strip():
            raise ValueError("compute_type must not be empty.")
        if self.beam_size < 1:
            raise ValueError("beam_size must be greater than zero.")
        if self.sample_rate < 1 or self.max_duration_seconds <= 0 or self.max_file_size_bytes < 1:
            raise ValueError("Audio sample rate and limits must be greater than zero.")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ASRConfig:
        values = os.environ if environ is None else environ

        # Check ASR_MODEL selection
        raw_model_sel = (values.get("ASR_MODEL") or "").strip().lower()
        raw_backend = values.get("ASR_BACKEND", "").strip().lower()

        if raw_backend == "faster_whisper":
            raise ValueError(
                "Faster-Whisper has been removed from the ASR pipeline. "
                "Please configure ASR_MODEL='whisper_turbo' (or ASR_BACKEND='whisper_turbo')."
            )
        if "phowhisper" in (raw_backend, raw_model_sel) or raw_model_sel.startswith("phowhisper"):
            raise ValueError(
                "PhoWhisper has been removed from the ASR pipeline: the ASR is Whisper large-v3-turbo. "
                "Set ASR_MODEL='whisper_turbo' (ASR_MODEL_NAME may point to a local copy of it)."
            )
        backend = "whisper_cpp" if raw_backend in ("whisper_cpp", "whispercpp") else "whisper_turbo"
        default_model = ASR_MODELS["whisper_turbo"]["model_id"]

        model_name = values.get("ASR_MODEL_NAME") or (
            values.get("ASR_MODEL")
            if values.get("ASR_MODEL") not in (
                "whisper_turbo",
                "turbo",
                "whisper-turbo",
                "large-v3-turbo",
            )
            else None
        ) or default_model

        if backend == "whisper_cpp":
            model_name = default_model  # the server holds its own ggml file; ASR_MODEL_NAME is for transformers

        # Auto-detect cuda if available and not explicitly requested
        requested_device = values.get("ASR_DEVICE")
        if not requested_device:
            try:
                import torch
                device = "cuda" if torch.cuda.is_available() else "cpu"
            except ImportError:
                device = "cpu"
        else:
            device = requested_device

        default_compute = "float16" if device in ("cuda", "auto") or device.startswith("cuda:") else "float32"
        compute_type = values.get("ASR_COMPUTE_TYPE", default_compute)

        return cls(
            backend=backend,
            model_name=model_name,
            language=values.get("ASR_LANGUAGE", "vi"),
            cpp_url=values.get("ASR_CPP_URL", "http://127.0.0.1:8012").rstrip("/"),
            cpp_audio_ctx=int(values.get("ASR_CPP_AUDIO_CTX", "0")),
            device=device,
            compute_type=compute_type,
            beam_size=_positive_int(values.get("ASR_BEAM_SIZE", "1"), "ASR_BEAM_SIZE"),
            vad_filter=_boolean(values.get("ASR_VAD_FILTER", "false"), "ASR_VAD_FILTER"),
            chunk_length_s=float(values.get("ASR_CHUNK_LENGTH_S", "30.0")),
            stride_length_s=float(values.get("ASR_STRIDE_LENGTH_S", "4.0")),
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
            prompt_enabled=_boolean(values.get("ASR_PROMPT_ENABLED", "false"), "ASR_PROMPT_ENABLED"),
            prompt_strategy=values.get("ASR_PROMPT_STRATEGY", "domain_aware").strip(),
            custom_prompt=values.get("ASR_CUSTOM_PROMPT", "").strip(),
            max_prompt_terms=_positive_int(values.get("ASR_MAX_PROMPT_TERMS", "30"), "ASR_MAX_PROMPT_TERMS"),
            max_prompt_tokens=_positive_int(values.get("ASR_MAX_PROMPT_TOKENS", "100"), "ASR_MAX_PROMPT_TOKENS"),
            include_brands=_boolean(values.get("ASR_INCLUDE_BRANDS", "true"), "ASR_INCLUDE_BRANDS"),
            include_products=_boolean(values.get("ASR_INCLUDE_PRODUCTS", "true"), "ASR_INCLUDE_PRODUCTS"),
            include_technical_terms=_boolean(values.get("ASR_INCLUDE_TECH_TERMS", "true"), "ASR_INCLUDE_TECH_TERMS"),
            condition_on_previous_text=_boolean(
                values.get("ASR_CONDITION_ON_PREVIOUS_TEXT", "true"), "ASR_CONDITION_ON_PREVIOUS_TEXT"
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
