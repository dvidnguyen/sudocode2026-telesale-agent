from __future__ import annotations

import pytest

from core.normalization.config import NormalizationConfig


def test_default_configuration() -> None:
    config = NormalizationConfig()
    assert config.provider == "yammdd"
    assert config.model_id == "yammdd/vietnamese-error-correction"
    assert config.device == "auto"
    assert config.cache_dir == "./models"
    assert config.num_beams == 4
    assert config.temperature == 0.0


def test_configuration_reads_provider_settings_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NORMALIZATION_PROVIDER", "yammdd")
    monkeypatch.setenv("NORMALIZATION_MODEL_ID", "yammdd/vietnamese-error-correction")
    monkeypatch.setenv("NORMALIZATION_DEVICE", "cpu")
    monkeypatch.setenv("NORMALIZATION_CACHE_DIR", "./test_models")
    monkeypatch.setenv("NORMALIZATION_MAX_INPUT_LENGTH", "256")
    monkeypatch.setenv("NORMALIZATION_MAX_NEW_TOKENS", "128")
    monkeypatch.setenv("NORMALIZATION_NUM_BEAMS", "2")
    monkeypatch.setenv("NORMALIZATION_TEMPERATURE", "0.2")

    config = NormalizationConfig.from_env()

    assert config.provider == "yammdd"
    assert config.model_id == "yammdd/vietnamese-error-correction"
    assert config.device == "cpu"
    assert config.cache_dir == "./test_models"
    assert config.max_input_length == 256
    assert config.max_new_tokens == 128
    assert config.num_beams == 2
    assert config.temperature == 0.2


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("NORMALIZATION_PROVIDER", "openrouter"),
        ("NORMALIZATION_PROVIDER", "gemini"),
        ("NORMALIZATION_MODEL_ID", "vinai/bartpho-syllable"),
        ("NORMALIZATION_DEVICE", "tpu"),
        ("NORMALIZATION_MAX_INPUT_LENGTH", "0"),
        ("NORMALIZATION_MAX_NEW_TOKENS", "-1"),
        ("NORMALIZATION_NUM_BEAMS", "0"),
        ("NORMALIZATION_TEMPERATURE", "3.0"),
    ],
)
def test_invalid_environment_configuration_raises_value_error(
    monkeypatch: pytest.MonkeyPatch,
    name: str,
    value: str,
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError):
        NormalizationConfig.from_env()
