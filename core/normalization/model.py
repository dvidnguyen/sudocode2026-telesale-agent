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


class NoOpNormalizationModel:
    model_name: str = "none"

    def normalize(self, text: str) -> ModelNormalizationResult:
        return ModelNormalizationResult(
            text=text,
            success=True,
            model_used=False,
            latency_ms=0.0,
            device="cpu",
        )


def get_normalization_model(
    config: NormalizationConfig | None = None,
) -> BaseTextNormalizationModel:
    """Return a no-op normalization model as external Seq2Seq models have been removed."""
    return NoOpNormalizationModel()


# Alias for backward compatibility if referenced
VietnameseErrorCorrectionNormalizer = get_normalization_model
BartphoTeencodeNormalizer = get_normalization_model
