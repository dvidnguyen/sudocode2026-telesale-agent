from __future__ import annotations

from pathlib import Path

import httpx
import pytest

from core.asr.config import ASRConfig
from core.asr.preprocessor import PreparedAudio
from core.asr.transcriber import get_transcriber
from core.asr.whisper_cpp import WhisperCppTranscriber, audio_ctx


def test_config_selects_the_server_backend() -> None:
    cfg = ASRConfig.from_env({"ASR_BACKEND": "whisper_cpp", "ASR_MODEL_NAME": "/models/hf-folder", "ASR_MODEL": "whisper_turbo",
                              "ASR_CPP_URL": "http://127.0.0.1:9/"})
    assert cfg.backend == "whisper_cpp" and cfg.cpp_url == "http://127.0.0.1:9"
    assert cfg.model_name == "openai/whisper-large-v3-turbo"  # same model, not the transformers folder
    assert isinstance(get_transcriber(cfg), WhisperCppTranscriber)


@pytest.mark.parametrize("seconds, ctx", [(1.0, 768), (14.0, 768), (14.1, 0), (30.0, 0)])
def test_long_clips_get_the_full_context(seconds: float, ctx: int) -> None:
    assert audio_ctx(seconds) == ctx


def _transcribe(handler, tmp_path: Path, seconds: float = 2.0):
    path = tmp_path / "a.wav"
    path.write_bytes(b"RIFF")
    client = httpx.Client(transport=httpx.MockTransport(handler))
    audio = PreparedAudio(path=path, duration_seconds=seconds, sample_rate=16_000, channels=1, _temporary_path=path)
    return WhisperCppTranscriber(ASRConfig(backend="whisper_cpp"), client).transcribe(audio)


def test_server_text_is_returned_without_non_speech_notes(tmp_path: Path) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert b'name="audio_ctx"\r\n\r\n0' in request.read()
        return httpx.Response(200, json={"text": " [BLANK_AUDIO] chị hỏi giá (tiếng ồn)\n"})

    result = _transcribe(handler, tmp_path)
    assert result.status == "success" and result.raw_text == "chị hỏi giá"


def test_a_server_failure_is_an_error_result(tmp_path: Path) -> None:
    result = _transcribe(lambda _: httpx.Response(500), tmp_path)
    assert result.status == "error" and result.error.code == "inference_failed"
