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
    "phowhisper": {
        "model_id": "vinai/PhoWhisper-small",
        "backend": "transformers",
    },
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
    # Audio fed in 30 s windows with stride. Whole long files made PhoWhisper repeat and invent sentences
    # (docs/architecture/voice/asr-benchmark.md). 0 = no chunking.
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
        valid_backends = {"whisper_turbo", "phowhisper", "transformers", "faster_whisper"}
        if self.backend not in valid_backends:
            raise ValueError(
                f"backend must be one of {valid_backends - {'faster_whisper'}}, got '{self.backend}'."
            )
        if self.backend == "phowhisper" and self.model_name == "openai/whisper-large-v3-turbo":
            object.__setattr__(self, "model_name", "vinai/PhoWhisper-small")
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
                "Please configure ASR_MODEL='whisper_turbo' (or ASR_BACKEND='whisper_turbo') "
                "or ASR_MODEL='phowhisper'."
            )

        if raw_model_sel in ("whisper_turbo", "turbo", "whisper-turbo", "large-v3-turbo"):
            backend = "whisper_turbo"
            default_model = ASR_MODELS["whisper_turbo"]["model_id"]
        elif raw_model_sel in ("phowhisper", "phowhisper-small", "phowhisper_small", "phowhisper-medium"):
            backend = "phowhisper"
            default_model = ASR_MODELS["phowhisper"]["model_id"]
        elif raw_backend in ("whisper_turbo", "whisper-turbo", "transformers"):
            backend = "whisper_turbo"
            default_model = ASR_MODELS["whisper_turbo"]["model_id"]
        elif raw_backend == "phowhisper":
            backend = "phowhisper"
            default_model = ASR_MODELS["phowhisper"]["model_id"]
        else:
            backend = "whisper_turbo"
            default_model = ASR_MODELS["whisper_turbo"]["model_id"]

        model_name = values.get("ASR_MODEL_NAME") or (
            values.get("ASR_MODEL")
            if values.get("ASR_MODEL") not in (
                "whisper_turbo",
                "turbo",
                "whisper-turbo",
                "large-v3-turbo",
                "phowhisper",
                "phowhisper-small",
                "phowhisper_small",
            )
            else None
        ) or default_model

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
