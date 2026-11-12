from __future__ import annotations

import asyncio
import time

from core.normalization.config import NormalizationConfig
from core.normalization.model import (
    BaseTextNormalizationModel,
    ModelNormalizationResult,
)
from core.normalization.normalizer import TextNormalizer


class FakeNormalizationModel:
    model_name = "yammdd/vietnamese-error-correction"

    def __init__(
        self,
        normalized_text: str | None = None,
        *,
        success: bool = True,
        warning: str | None = None,
        latency_ms: float = 12.5,
        device: str = "cpu",
    ) -> None:
        self.normalized_text = normalized_text
        self.success = success
        self.warning = warning
        self.latency_ms = latency_ms
        self.device = device
        self.calls: list[str] = []

    def normalize(self, text: str) -> ModelNormalizationResult:
        self.calls.append(text)
        return ModelNormalizationResult(
            text=self.normalized_text if self.normalized_text is not None else text,
            success=self.success,
            model_used=True,
            warning=self.warning,
            latency_ms=self.latency_ms,
            device=self.device,
        )


def _config(**overrides: object) -> NormalizationConfig:
    return NormalizationConfig(**overrides)


def test_model_output_flows_through_normalizer() -> None:
    model = FakeNormalizationModel("Sản phẩm này có ship COD không ạ?")
    normalizer = TextNormalizer(_config(enable_domain_correction=False, enable_itn=False), model)

    result = normalizer.normalize("sp nay co ship cod k a?")

    assert result.status == "success"
    assert result.raw_text == "sp nay co ship cod k a?"
    assert result.normalized_text == "Sản phẩm này có ship COD không ạ?"
    assert model.calls == ["sp nay co ship cod k a?"]
    assert result.metadata["provider"] == "yammdd"
    assert result.metadata["model"] == "yammdd/vietnamese-error-correction"
    assert result.metadata["provider_latency_ms"] == 12.5
    assert result.metadata["fallback_used"] is False
    assert result.metadata["model_inference_success"] is True
    assert result.metadata["needs_review"] is False

    # Check logical result dictionary contract
    d = result.to_dict()
    assert d["normalized_text"] == "Sản phẩm này có ship COD không ạ?"
    assert d["fallback_used"] is False
    assert d["model_inference_success"] is True
    assert d["needs_review"] is False
    assert len(d["changes"]) == 1


def test_critical_literal_changes_preserve_original_and_require_review() -> None:
    # Unaccented input, so the model stage runs (accented text no longer triggers it).
    original = "e goi so 0912345678 luc 14:30, mua 2 sp size M gia 500k"
    changed = "em gọi số 0912345679 lúc 14:30, mua 3 sản phẩm size L giá 500k"
    model = FakeNormalizationModel(changed)
    result = TextNormalizer(_config(), model).normalize(original)

    assert result.status == "needs_review"
    assert result.normalized_text == original
    assert result.warnings == ("normalization_critical_information_changed",)
    assert result.metadata["model_inference_success"] is True
    assert result.metadata["fallback_used"] is False
    assert result.metadata["needs_review"] is True


def test_hallucinated_critical_literal_is_rejected() -> None:
    original = "shop oi san pham nay con hang khong"
    changed = "shop ơi sản phẩm này còn hàng không, giá 500k"
    model = FakeNormalizationModel(changed)
    result = TextNormalizer(_config(), model).normalize(original)

    assert result.status == "needs_review"
    assert result.normalized_text == original
    assert result.warnings == ("normalization_critical_information_changed",)


def test_model_failure_keeps_original_and_surfaces_warning() -> None:
    original = "sp nay co ship cod k a"
    model = FakeNormalizationModel(
        success=False,
        warning="model_inference_failed",
    )
    result = TextNormalizer(_config(), model).normalize(original)

    assert result.status == "needs_review"
    assert result.normalized_text == original
    assert result.warnings == ("model_inference_failed",)
    assert result.metadata["model_inference_success"] is False
    assert result.metadata["fallback_used"] is False


def test_invalid_and_empty_inputs_do_not_call_model() -> None:
    model = FakeNormalizationModel("unused")
    normalizer = TextNormalizer(_config(max_text_length=5), model)

    assert normalizer.normalize("  \x00 \n").status == "needs_review"
    assert normalizer.normalize("x" * 10).status == "needs_review"
    assert normalizer.normalize(3).status == "needs_review"  # type: ignore[arg-type]
    assert model.calls == []


def test_async_normalization_does_not_block_event_loop() -> None:
    class SlowModel(FakeNormalizationModel):
        def normalize(self, text: str) -> ModelNormalizationResult:
            time.sleep(0.05)
            return super().normalize(text)

    async def run() -> tuple[bool, str | None]:
        normalizer = TextNormalizer(_config(), SlowModel("hello"))
        task = asyncio.create_task(normalizer.normalize_async("hello"))
        await asyncio.sleep(0.005)
        remained_responsive = not task.done()
        result = await task
        return remained_responsive, result.normalized_text

    remained_responsive, output = asyncio.run(run())
    assert remained_responsive
    assert output == "hello"
