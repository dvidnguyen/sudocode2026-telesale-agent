from __future__ import annotations

import wave
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from core.asr.config import ASRConfig
from core.asr.preprocessor import PreparedAudio
from core.asr.transcriber import WhisperTurboTranscriber, get_transcriber


def _create_wav(path: Path, seconds: float = 1.0) -> Path:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16_000)
        frames = int(seconds * 16_000)
        wav_file.writeframes(b"\x00\x00" * frames)
    return path


def test_whisper_turbo_initialization() -> None:
    cfg = ASRConfig(backend="whisper_turbo", model_name="openai/whisper-large-v3-turbo")
    transcriber = WhisperTurboTranscriber(cfg)
    assert transcriber.config.backend == "whisper_turbo"
    assert transcriber.config.model_name == "openai/whisper-large-v3-turbo"
    assert transcriber._pipe is None


def test_whisper_turbo_with_mocked_pipeline(tmp_path: Path) -> None:
    audio_path = _create_wav(tmp_path / "test.wav", seconds=2.5)
    prep = PreparedAudio(
        path=audio_path,
        duration_seconds=2.5,
        sample_rate=16_000,
        channels=1,
        _temporary_path=audio_path,
    )

    mock_pipe = MagicMock()
    mock_pipe.return_value = {
        "text": "Dạ em chào anh, em gọi từ shop ạ",
        "chunks": [
            {"timestamp": (0.0, 1.2), "text": "Dạ em chào anh,"},
            {"timestamp": (1.2, 2.5), "text": " em gọi từ shop ạ"},
        ],
    }

    transcriber = WhisperTurboTranscriber(
        ASRConfig(backend="whisper_turbo", model_name="openai/whisper-large-v3-turbo")
    )
    transcriber._pipe = mock_pipe

    result = transcriber.transcribe(prep)

    assert result.status == "success"
    assert result.raw_text == "Dạ em chào anh, em gọi từ shop ạ"
    assert len(result.segments) == 2
    assert result.segments[0].start == 0.0
    assert result.segments[0].end == 1.2
    assert result.segments[0].text == "Dạ em chào anh,"
    assert result.metadata["backend"] == "whisper_turbo"
    assert result.metadata["model"] == "openai/whisper-large-v3-turbo"
    assert "inference_time_ms" in result.metadata
    assert "real_time_factor" in result.metadata


def test_whisper_turbo_unload(tmp_path: Path) -> None:
    transcriber = WhisperTurboTranscriber()
    mock_pipe = MagicMock()
    transcriber._pipe = mock_pipe
    assert transcriber._pipe is not None

    transcriber.unload()
    assert transcriber._pipe is None


def test_whisper_turbo_chunking_configuration() -> None:
    cfg = ASRConfig(backend="whisper_turbo", chunk_length_s=30.0, stride_length_s=4.0)
    assert cfg.chunk_length_s == 30.0
    assert cfg.stride_length_s == 4.0
    t = get_transcriber(cfg)
    assert isinstance(t, WhisperTurboTranscriber)


def test_whisper_turbo_error_handling(tmp_path: Path, monkeypatch) -> None:
    audio_path = _create_wav(tmp_path / "test.wav", seconds=1.0)
    prep = PreparedAudio(
        path=audio_path,
        duration_seconds=1.0,
        sample_rate=16_000,
        channels=1,
        _temporary_path=audio_path,
    )

    transcriber = WhisperTurboTranscriber()
    mock_pipe = MagicMock()
    mock_pipe.side_effect = RuntimeError("CUDA out of memory")
    transcriber._pipe = mock_pipe

    result = transcriber.transcribe(prep)
    assert result.status == "error"
    assert result.error is not None
    assert result.error.code == "out_of_memory"


def test_voice_asr_clean_does_not_drop_dialogue():
    from core.voice.asr import clean

    # Mixed dialogue and YouTube outro: dialogue must be kept
    text = "Dạ vâng shop em có giao hàng. Hãy subscribe cho kênh Ghiền Mì Gõ để không bỏ lỡ những video hấp dẫn."
    cleaned = clean(text)
    assert "Dạ vâng shop em có giao hàng" in cleaned
    assert "Ghiền Mì Gõ" not in cleaned
    assert "subscribe" not in cleaned

    # Pure hallucination: should return empty string
    pure_hallucination = "Hãy subscribe cho kênh Ghiền Mì Gõ."
    assert clean(pure_hallucination) == ""

    # Normal dialogue: preserved 100%
    normal_text = "Anh lấy máy lọc không khí nhé"
    assert clean(normal_text) == normal_text
