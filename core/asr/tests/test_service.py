from __future__ import annotations

import wave
from pathlib import Path

import pytest

from core.asr.schemas import ASRResult, TranscriptSegment
from core.asr.service import ASRService

pytest.importorskip("av", reason="the preprocessor needs the asr extra: pip install -e '.[asr]'")


class FakeTranscriber:
    def __init__(self) -> None:
        self.path: Path | None = None

    def transcribe(self, audio):
        self.path = audio.path
        return ASRResult(
            status="success",
            raw_text="em muốn mua năm trăm nghìn đồng",
            language="vi",
            segments=(TranscriptSegment(0.0, 0.2, "em muốn mua năm trăm nghìn đồng"),),
            metadata={"model": "fake"},
        )


def _write_wav(path: Path) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16_000)
        audio.writeframes(b"\x00\x00" * 1600)


def test_asr_service_preprocesses_and_returns_raw_transcript(tmp_path: Path) -> None:
    source = tmp_path / "call.wav"
    _write_wav(source)
    transcriber = FakeTranscriber()

    result = ASRService(transcriber=transcriber).transcribe(source)

    assert result.status == "success"
    assert result.raw_text == "em muốn mua năm trăm nghìn đồng"
    assert result.segments[0].text == result.raw_text
    assert transcriber.path is not None
    assert transcriber.path != source
    assert not transcriber.path.exists()


def test_asr_service_returns_preprocessing_error_as_structured_result(tmp_path: Path) -> None:
    result = ASRService().transcribe(tmp_path / "missing.wav")

    assert result.status == "error"
    assert result.raw_text is None
    assert result.error is not None
    assert result.error.code == "missing_file"
