from __future__ import annotations

from unittest.mock import MagicMock

import pytest

torch = pytest.importorskip("torch")

from core.normalization.config import NormalizationConfig
from core.normalization.model import get_normalization_model
from core.normalization.providers.yammdd_provider import YammddNormalizer


def test_factory_returns_yammdd() -> None:
    model = get_normalization_model(NormalizationConfig())
    assert isinstance(model, YammddNormalizer)


def test_lazy_loading_does_not_initialize_model_on_init() -> None:
    normalizer = YammddNormalizer(NormalizationConfig())
    assert not normalizer.is_available
    assert normalizer._model is None
    assert normalizer._tokenizer is None


def test_device_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)

    cpu_norm = YammddNormalizer(NormalizationConfig(device="cpu"))
    assert cpu_norm._resolve_device() == "cpu"

    auto_norm = YammddNormalizer(NormalizationConfig(device="auto"))
    assert auto_norm._resolve_device() == "cpu"

    cuda_norm = YammddNormalizer(NormalizationConfig(device="cuda"))
    with pytest.raises(RuntimeError, match="CUDA is requested"):
        cuda_norm._resolve_device()

    monkeypatch.setattr(torch.cuda, "is_available", lambda: True)
    assert auto_norm._resolve_device() == "cuda"
    assert cuda_norm._resolve_device() == "cuda"


def test_normalize_with_mocked_model() -> None:
    mock_tokenizer = MagicMock()
    mock_tokenizer.return_value = {"input_ids": torch.tensor([[1, 2, 3]])}
    mock_tokenizer.decode.return_value = "Sản phẩm này có ship COD không anh"

    mock_model = MagicMock()
    mock_model.generate.return_value = torch.tensor([[1, 2, 3]])

    normalizer = YammddNormalizer(NormalizationConfig())
    normalizer._tokenizer = mock_tokenizer
    normalizer._model = mock_model
    normalizer._resolved_device = "cpu"

    result = normalizer.normalize("sp nay co ship cod k a")

    assert result.success is True
    assert result.text == "Sản phẩm này có ship COD không anh"
    assert result.model_used is True
    assert result.warning is None
    assert result.device == "cpu"
    mock_model.generate.assert_called_once()


def test_empty_input_returns_safe_failure_without_inference() -> None:
    mock_model = MagicMock()
    normalizer = YammddNormalizer(NormalizationConfig())
    normalizer._model = mock_model

    result = normalizer.normalize("   ")
    assert result.success is False
    assert result.warning == "empty_input"
    mock_model.generate.assert_not_called()


def test_invalid_input_type_returns_safe_failure() -> None:
    normalizer = YammddNormalizer(NormalizationConfig())
    result = normalizer.normalize(12345)  # type: ignore[arg-type]
    assert result.success is False
    assert result.warning == "invalid_input"
