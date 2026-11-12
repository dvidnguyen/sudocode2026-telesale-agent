from __future__ import annotations

from unittest.mock import MagicMock

from core.normalization.config import NormalizationConfig
from core.normalization.model import ModelNormalizationResult
from core.normalization.normalizer import TextNormalizer


class EchoModel:
    model_name = "duckling2211/bartpho-teencode-vilexnorm"

    def normalize(self, text: str) -> ModelNormalizationResult:
        return ModelNormalizationResult(
            text=text,
            success=True,
            model_used=True,
            latency_ms=1.0,
            device="cpu",
        )


def test_normalization_does_not_apply_deterministic_number_rewrites() -> None:
    raw = "giá năm trăm nghìn đồng"
    result = TextNormalizer(
        NormalizationConfig(enable_itn=False, enable_domain_correction=False),
        EchoModel(),
    ).normalize(raw)

    assert result.status == "success"
    assert result.normalized_text == raw
    assert result.normalization_events == ()
    assert result.metadata["fallback_used"] is False


def test_model_failure_does_not_trigger_lexical_fallback() -> None:
    raw = "mua 2 sp gia 500k"
    mock_model = MagicMock()
    mock_model.normalize.return_value = ModelNormalizationResult(
        text=raw,
        success=False,
        model_used=False,
        warning="model_load_failed",
    )
    cfg = NormalizationConfig(enable_itn=False, enable_domain_correction=False)
    result = TextNormalizer(cfg, mock_model).normalize(raw)

    assert result.status == "needs_review"
    assert result.normalized_text == raw
    assert result.metadata["fallback_used"] is False
    assert result.warnings == ("model_load_failed",)
