from __future__ import annotations

import pytest

from core.asr.config import ASRConfig


def test_config_defaults_to_local_vietnamese_whisper() -> None:
    config = ASRConfig()

    assert config.model_name == "small"
    assert config.language == "vi"
    assert config.device == "cpu"
    assert config.compute_type == "int8"
    assert config.sample_rate == 16_000


def test_config_reads_environment() -> None:
    config = ASRConfig.from_env(
        {
            "ASR_MODEL_NAME": "base",
            "ASR_LANGUAGE": "vi",
            "ASR_DEVICE": "cuda",
            "ASR_COMPUTE_TYPE": "float16",
            "ASR_BEAM_SIZE": "3",
            "ASR_VAD_FILTER": "yes",
            "ASR_SAMPLE_RATE": "16000",
            "ASR_MAX_DURATION_SECONDS": "120",
            "ASR_MAX_FILE_SIZE_BYTES": "5000",
        }
    )

    assert config.model_name == "base"
    assert config.device == "cuda"
    assert config.beam_size == 3
    assert config.vad_filter is True
    assert config.max_duration_seconds == 120
    assert config.max_file_size_bytes == 5000


@pytest.mark.parametrize(
    "values",
    [
        {"ASR_BEAM_SIZE": "0"},
        {"ASR_SAMPLE_RATE": "bad"},
        {"ASR_MAX_DURATION_SECONDS": "0"},
        {"ASR_VAD_FILTER": "maybe"},
    ],
)
def test_invalid_environment_configuration_is_rejected(values: dict[str, str]) -> None:
    with pytest.raises(ValueError):
        ASRConfig.from_env(values)
