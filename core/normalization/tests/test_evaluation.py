from __future__ import annotations

import json

from core.normalization.config import NormalizationConfig
from core.normalization.evaluate import DEFAULT_DATASET, evaluate_samples
from core.normalization.model import ModelNormalizationResult
from core.normalization.normalizer import TextNormalizer


class EchoModel:
    model_name = "duckling2211/bartpho-teencode-vilexnorm"

    def normalize(self, text: str) -> ModelNormalizationResult:
        return ModelNormalizationResult(
            text=text,
            success=True,
            model_used=True,
            latency_ms=5.0,
            device="cpu",
        )


def _normalizer() -> TextNormalizer:
    return TextNormalizer(
        NormalizationConfig(),
        EchoModel(),
    )


def test_independent_fixture_reports_each_sample_and_bartpho_baseline() -> None:
    samples = json.loads(DEFAULT_DATASET.read_text(encoding="utf-8"))["samples"]

    report = evaluate_samples(samples, normalizer=_normalizer())

    assert report["sample_count"] == 30
    assert 0.0 <= report["exact_match"] <= 1.0
    assert report["status_counts"] == {"success": 30}
    assert report["bartpho_baseline"]["experiment"] == "A_current"
    assert report["bartpho_baseline"]["metrics"]["sample_count"] == 30
    assert report["bartpho_baseline"]["semantic_metrics"] is None
    assert report["samples"][0]["bartpho_actual"]["actual"]
    assert report["provider"] == "yammdd"
    assert report["model"] == "yammdd/vietnamese-error-correction"


def test_semantic_review_metrics_use_only_manually_reviewed_samples() -> None:
    samples = [
        {
            "id": "safe-change",
            "input_text": "shop oi",
            "expected_normalized_text": "Shop ơi",
            "critical_terms": [],
        },
        {
            "id": "meaning-change",
            "input_text": "em muon mau xanh",
            "expected_normalized_text": "Em muốn màu xanh",
            "critical_terms": [],
        },
    ]

    class CaseModel(EchoModel):
        def normalize(self, text: str) -> ModelNormalizationResult:
            output = {
                "shop oi": "Shop ơi",
                "em muon mau xanh": "Em muốn màu đỏ",
            }[text]
            return ModelNormalizationResult(
                text=output,
                success=True,
                model_used=True,
                latency_ms=5.0,
                device="cpu",
            )

    report = evaluate_samples(
        samples,
        normalizer=TextNormalizer(
            NormalizationConfig(),
            CaseModel(),
        ),
        semantic_reviews={
            "safe-change": {
                "meaning_preserved": True,
                "meaning_changed": False,
            },
            "meaning-change": {
                "meaning_preserved": False,
                "meaning_changed": True,
            },
        },
    )

    assert report["semantic_preservation_rate"] == 0.5
    assert report["semantic_reviewed_samples"] == 2
    assert report["false_normalization_rate"] == 0.5
    assert report["meaning_changing_outputs"] == 1
