from __future__ import annotations

import pytest

from core.asr.config import ASRConfig


def test_config_defaults_to_local_vietnamese_whisper_turbo() -> None:
    config = ASRConfig()

    assert config.backend == "whisper_turbo"
    assert config.model_name == "openai/whisper-large-v3-turbo"
    assert config.language == "vi"
    assert config.device == "cuda"
    assert config.compute_type == "float16"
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


def test_config_model_selection() -> None:
    cfg_turbo = ASRConfig.from_env({"ASR_MODEL": "whisper_turbo"})
    assert cfg_turbo.backend == "whisper_turbo"
    assert cfg_turbo.model_name == "openai/whisper-large-v3-turbo"


@pytest.mark.parametrize("values", [{"ASR_MODEL": "phowhisper"}, {"ASR_BACKEND": "phowhisper"}, {"ASR_MODEL": "phowhisper-small"}])
def test_phowhisper_is_rejected(values) -> None:
    with pytest.raises(ValueError, match="PhoWhisper has been removed"):
        ASRConfig.from_env(values)


def test_faster_whisper_is_rejected_from_pipeline() -> None:
    with pytest.raises(ValueError, match="Faster-Whisper has been removed"):
        ASRConfig.from_env({"ASR_BACKEND": "faster_whisper"})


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
