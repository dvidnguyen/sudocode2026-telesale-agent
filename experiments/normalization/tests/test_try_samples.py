from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from core.normalization.config import NormalizationConfig
from core.normalization.model import ModelNormalizationResult
from core.normalization.normalizer import TextNormalizer
from experiments.normalization.try_samples import DEFAULT_SAMPLES, main, normalize_samples


class MockModel:
    model_name = "duckling2211/bartpho-teencode-vilexnorm"

    def normalize(self, text: str) -> ModelNormalizationResult:
        return ModelNormalizationResult(
            text=text,
            success=True,
            model_used=True,
            latency_ms=1.0,
            device="cpu",
        )


def test_normalize_samples_returns_one_result_per_input() -> None:
    normalizer = TextNormalizer(
        NormalizationConfig(enable_domain_correction=False, enable_itn=False), MockModel()
    )
    results = normalize_samples(
        ["sp nay co ship cod k a", "bốn triệu tám trăm chín mươi"],
        normalizer=normalizer,
    )

    assert len(results) == 2
    assert results[0]["status"] == "success"
    assert results[0]["normalized_text"] == "sp nay co ship cod k a"
    assert results[1]["raw_text"] == "bốn triệu tám trăm chín mươi"
    assert results[1]["status"] == "success"


def test_default_playground_samples_run(capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    mock_normalizer = MagicMock()
    mock_result = MagicMock()
    mock_result.raw_text = "sample"
    mock_result.normalized_text = "sample"
    mock_result.status = "success"
    mock_result.warnings = ()
    mock_result.metadata = {"model": "mock"}
    mock_normalizer.normalize.return_value = mock_result

    monkeypatch.setattr(
        "experiments.normalization.try_samples.TextNormalizer",
        lambda *args, **kwargs: mock_normalizer,
    )
    assert main([]) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["sample_count"] == 19
    assert DEFAULT_SAMPLES.exists()
