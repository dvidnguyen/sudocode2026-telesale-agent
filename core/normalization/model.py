from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from core.normalization.config import NormalizationConfig


@dataclass(frozen=True)
class ModelNormalizationResult:
    text: str
    success: bool
    model_used: bool
    warning: str | None = None
    latency_ms: float = 0.0
    initialization_latency_ms: float = 0.0
    device: str = "cpu"


class BaseTextNormalizationModel(Protocol):
    model_name: str

    def normalize(self, text: str) -> ModelNormalizationResult:
        """Return an explicit inference result, including success and warning metadata."""
        ...


def get_normalization_model(
    config: NormalizationConfig | None = None,
) -> BaseTextNormalizationModel:
    """Factory to instantiate the Yammdd normalization model provider."""
    cfg = config or NormalizationConfig.from_env()
    from core.normalization.providers.yammdd_provider import YammddNormalizer

    return YammddNormalizer(cfg)


# Alias for backward compatibility if referenced
VietnameseErrorCorrectionNormalizer = get_normalization_model
BartphoTeencodeNormalizer = get_normalization_model
