from __future__ import annotations

from core.normalization.config import NormalizationConfig
from core.normalization.model import NoOpNormalizationModel, get_normalization_model


def test_factory_returns_no_op_model() -> None:
    model = get_normalization_model(NormalizationConfig())
    assert isinstance(model, NoOpNormalizationModel)
    assert model.model_name == "none"

    res = model.normalize("sp nay co tot khong")
    assert res.success is True
    assert res.model_used is False
    assert res.text == "sp nay co tot khong"
