from __future__ import annotations

import wave
from pathlib import Path
from unittest.mock import MagicMock

import torch

from core.asr.schemas import ASRErrorInfo, ASRResult
from core.asr.service import ASRService
from core.input_processing.processor import InputProcessor
from core.normalization.config import NormalizationConfig
from core.normalization.normalizer import TextNormalizer
from core.normalization.providers.yammdd_provider import YammddNormalizer


class FakeNormalizationModel:
    model_name = "yammdd/vietnamese-error-correction"

    def normalize(self, text: str):
        from core.normalization.model import ModelNormalizationResult

        normalized = {
            "e muon mua 2 sp gia 500k": "Em muốn mua 2 sản phẩm giá 500k",
            "ko": "ko",
        }.get(text, text)
        return ModelNormalizationResult(
            text=normalized,
            success=True,
            model_used=True,
            latency_ms=10.0,
            device="cpu",
        )


class FakeASRService:
    def __init__(self, raw_text: str | None = None, error: bool = False) -> None:
        self.raw_text = raw_text
        self.error = error

    def transcribe(self, audio):
        if self.error:
            return ASRResult(
                status="error",
                raw_text=None,
                language=None,
                error=ASRErrorInfo("invalid_audio", "Input is invalid."),
            )
        return ASRResult(
            status="success",
            raw_text=self.raw_text,
            language="vi",
            metadata={"model": "fake"},
        )


class FakeTranscriber:
    def transcribe(self, audio):
        assert audio.sample_rate == 16_000
        assert audio.channels == 1
        return ASRResult(
            status="success",
            raw_text="e muon mua 2 sp gia 500k",
            language="vi",
            metadata={"model": "fake"},
        )


def _write_wav(path: Path) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\x00\x00" * 1600)


def test_text_and_voice_inputs_share_the_same_normalizer(tmp_path: Path) -> None:
    raw = "e muon mua 2 sp gia 500k"
    audio = tmp_path / "call.wav"
    _write_wav(audio)
    processor = InputProcessor(
        normalizer=TextNormalizer(
            NormalizationConfig(),
            FakeNormalizationModel(),
        ),
        asr_service=ASRService(transcriber=FakeTranscriber()),
    )

    from_text = processor.process_text(raw)
    from_audio = processor.process_audio(audio)

    assert from_text.normalized_text == from_audio.normalized_text
    assert from_text.input_type == "text"
    assert from_audio.input_type == "audio"
    assert from_text.raw_text == raw
    assert from_audio.raw_text == raw
    assert from_text.normalized_text == "Em muốn mua 2 sản phẩm giá 500k"
    assert from_audio.normalized_text == "Em muốn mua 2 sản phẩm giá 500k"
    assert from_text.to_dict()["metadata"]["asr"] is None
    assert from_audio.to_dict()["metadata"]["asr"] == {"model": "fake"}


def test_text_processing_does_not_call_asr() -> None:
    class UnusedASR:
        def transcribe(self, audio):
            raise AssertionError("Text input must bypass ASR.")

    result = InputProcessor(
        normalizer=TextNormalizer(
            NormalizationConfig(),
            FakeNormalizationModel(),
        ),
        asr_service=UnusedASR(),
    ).process_text("ko")

    assert result.normalized_text == "ko"
    assert result.status == "success"


def test_audio_error_is_returned_without_normalization(tmp_path: Path) -> None:
    audio = tmp_path / "invalid.wav"
    audio.write_bytes(b"invalid")
    result = InputProcessor(asr_service=FakeASRService(error=True)).process_audio(audio)

    assert result.status == "error"
    assert result.raw_text is None
    assert result.normalized_text is None
    assert result.error is not None
    assert result.error.source == "asr"


def test_text_and_audio_use_local_yammdd_through_normalizer(
    tmp_path: Path,
) -> None:
    raw = "e muon mua 2 sp gia 500k"
    expected = "Em muốn mua 2 sản phẩm giá 500k"

    mock_tokenizer = MagicMock()
    mock_tokenizer.return_value = {"input_ids": torch.tensor([[1, 2, 3]])}
    mock_tokenizer.decode.return_value = expected

    mock_model = MagicMock()
    mock_model.generate.return_value = torch.tensor([[1, 2, 3]])

    config = NormalizationConfig()
    normalizer_model = YammddNormalizer(config)
    normalizer_model._tokenizer = mock_tokenizer
    normalizer_model._model = mock_model
    normalizer_model._resolved_device = "cpu"

    processor = InputProcessor(
        normalizer=TextNormalizer(config, normalizer_model),
        asr_service=FakeASRService(raw_text=raw),
    )
    audio = tmp_path / "call.wav"
    _write_wav(audio)

    from_text = processor.process_text(raw)
    from_audio = processor.process_audio(audio)

    assert from_text.normalized_text == expected
    assert from_audio.normalized_text == expected
    assert from_text.metadata["provider"] == "yammdd"
    assert from_audio.metadata["provider"] == "yammdd"
    assert from_text.metadata["model"] == "yammdd/vietnamese-error-correction"
    assert from_audio.metadata["model"] == "yammdd/vietnamese-error-correction"
    assert mock_model.generate.call_count == 2
    assert from_audio.metadata["asr"] == {"model": "fake"}
