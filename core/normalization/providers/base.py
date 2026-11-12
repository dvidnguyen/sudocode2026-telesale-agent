from __future__ import annotations

from typing import Protocol

from core.normalization.model import ModelNormalizationResult


class BaseTextNormalizationModel(Protocol):
    model_name: str

    def normalize(self, text: str) -> ModelNormalizationResult:
        """Return an explicit inference result, including success and warning metadata."""
        ...
