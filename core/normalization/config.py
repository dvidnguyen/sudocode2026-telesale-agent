from __future__ import annotations

import os
from dataclasses import dataclass


SUPPORTED_PROVIDERS = {
    "yammdd",
    "yammdd_local",
    "huggingface_local",
}

SUPPORTED_MODELS = {
    "yammdd/vietnamese-error-correction",
}


@dataclass(frozen=True)
class NormalizationConfig:
    provider: str = "yammdd"
    model_id: str = "yammdd/vietnamese-error-correction"
    device: str = "auto"
    cache_dir: str | None = "./models"
    max_input_length: int = 512
    max_new_tokens: int = 256
    num_beams: int = 4
    temperature: float = 0.0
    max_text_length: int = 100_000
    enable_domain_correction: bool = True
    enable_itn: bool = True

    def __post_init__(self) -> None:
        if self.provider not in SUPPORTED_PROVIDERS:
            raise ValueError(
                f"NORMALIZATION_PROVIDER must be one of {sorted(SUPPORTED_PROVIDERS)}."
            )
        if self.model_id not in SUPPORTED_MODELS:
            raise ValueError(
                f"NORMALIZATION_MODEL_ID must be one of {sorted(SUPPORTED_MODELS)}."
            )
        if self.device not in {"auto", "cpu", "cuda"}:
            raise ValueError("NORMALIZATION_DEVICE must be 'auto', 'cpu', or 'cuda'.")
        if self.max_input_length < 1:
            raise ValueError("NORMALIZATION_MAX_INPUT_LENGTH must be greater than zero.")
        if self.max_new_tokens < 1:
            raise ValueError("NORMALIZATION_MAX_NEW_TOKENS must be greater than zero.")
        if self.num_beams < 1:
            raise ValueError("NORMALIZATION_NUM_BEAMS must be an integer greater than or equal to 1.")
        if not 0.0 <= self.temperature <= 2.0:
            raise ValueError("NORMALIZATION_TEMPERATURE must be between 0.0 and 2.0.")
        if self.max_text_length < 1:
            raise ValueError("max_text_length must be greater than zero.")

    @classmethod
    def from_env(cls) -> NormalizationConfig:
        cache_dir_val = os.getenv("NORMALIZATION_CACHE_DIR", "./models")
        if cache_dir_val is not None:
            cache_dir_val = cache_dir_val.strip() or None

        provider = os.getenv("NORMALIZATION_PROVIDER", "yammdd").strip().lower()
        model_id = os.getenv("NORMALIZATION_MODEL_ID", "yammdd/vietnamese-error-correction").strip()
        num_beams = _int_env("NORMALIZATION_NUM_BEAMS", 4)

        return cls(
            provider=provider,
            model_id=model_id,
            device=os.getenv("NORMALIZATION_DEVICE", "auto").strip().lower(),
            cache_dir=cache_dir_val,
            max_input_length=_int_env("NORMALIZATION_MAX_INPUT_LENGTH", 512),
            max_new_tokens=_int_env("NORMALIZATION_MAX_NEW_TOKENS", 256),
            num_beams=num_beams,
            temperature=_float_env("NORMALIZATION_TEMPERATURE", 0.0),
            max_text_length=_int_env("NORMALIZATION_MAX_TEXT_LENGTH", 100_000),
        )


def _float_env(name: str, default: float) -> float:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return float(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number.") from exc


def _int_env(name: str, default: int) -> int:
    value = os.getenv(name)
    if value is None or not value.strip():
        return default
    try:
        return int(value)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer.") from exc
