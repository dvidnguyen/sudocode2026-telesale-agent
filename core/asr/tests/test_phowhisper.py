from __future__ import annotations

import wave
from pathlib import Path
from unittest.mock import MagicMock


from core.asr.config import ASRConfig
from core.asr.evaluate import evaluate_asr_dataset
from core.asr.preprocessor import PreparedAudio
from core.asr.transcriber import WhisperTurboTranscriber, PhoWhisperTranscriber, get_transcriber
import pytest


def _create_wav(path: Path) -> Path:
    with wave.open(str(path), "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(16_000)
        wav_file.writeframes(b"\x00\x00" * 16_000)  # 1.0 second
    return path


def test_backend_config_and_factory() -> None:
    cfg_turbo = ASRConfig(backend="whisper_turbo")
    assert cfg_turbo.backend == "whisper_turbo"
    t_turbo = get_transcriber(cfg_turbo)
    assert isinstance(t_turbo, WhisperTurboTranscriber)

    cfg_pho = ASRConfig(backend="phowhisper")
    assert cfg_pho.backend == "phowhisper"
    t_pho = get_transcriber(cfg_pho)
    assert isinstance(t_pho, PhoWhisperTranscriber)

    with pytest.raises(ValueError, match="Faster-Whisper has been removed"):
        get_transcriber(ASRConfig(backend="faster_whisper"))


def test_phowhisper_transcriber_with_mocked_pipeline(tmp_path: Path) -> None:
    audio_path = _create_wav(tmp_path / "test.wav")
    prep = PreparedAudio(
        path=audio_path,
        duration_seconds=1.0,
        sample_rate=16_000,
        channels=1,
        _temporary_path=audio_path,
    )

    mock_pipe = MagicMock()
    mock_pipe.return_value = {
        "text": "xin chào em là tư vấn viên",
        "chunks": [
            {"timestamp": (0.0, 0.5), "text": "xin chào"},
            {"timestamp": (0.5, 1.0), "text": " em là tư vấn viên"},
        ],
    }

    transcriber = PhoWhisperTranscriber(ASRConfig(backend="phowhisper", model_name="small"))
    transcriber._pipe = mock_pipe

    result = transcriber.transcribe(prep)

    assert result.status == "success"
    assert result.raw_text == "xin chào em là tư vấn viên"
    assert len(result.segments) == 2
    assert result.segments[0].start == 0.0
    assert result.segments[0].end == 0.5
    assert result.segments[0].text == "xin chào"
    assert result.metadata["backend"] == "phowhisper"
    assert "inference_time_ms" in result.metadata
    assert "real_time_factor" in result.metadata


def test_evaluate_asr_with_normalized_metrics(tmp_path: Path) -> None:
    _create_wav(tmp_path / "a1.wav")  # the dataset below points at this file
    dataset_file = tmp_path / "eval.json"
    dataset_file.write_text(
        """{
            "samples": [
                {
                    "audio": "a1.wav",
                    "reference": "bốn triệu tám trăm chín mươi"
                }
            ]
        }""",
        encoding="utf-8",
    )

    class MockASRService:
        def __init__(self, config=None):
            pass

        def transcribe(self, audio):
            from core.asr.schemas import ASRResult, TranscriptSegment
            return ASRResult(
                status="success",
                raw_text="bốn triệu tám trăm chín mươi",
                language="vi",
                segments=(TranscriptSegment(0.0, 1.0, "bốn triệu tám trăm chín mươi"),),
                metadata={"inference_time_ms": 120.0, "real_time_factor": 0.12},
            )

    import core.asr.evaluate as ev_mod
    orig_service = ev_mod.ASRService
    ev_mod.ASRService = MockASRService
    try:
        report = evaluate_asr_dataset(dataset_file)
        assert report["sample_count"] == 1
        assert report["successful_count"] == 1
        assert report["raw_wer"] == 0.0  # Perfect match with reference words
        assert report["p50_latency_ms"] == 120.0
        assert report["mean_rtf"] == 0.12
    finally:
        ev_mod.ASRService = orig_service
