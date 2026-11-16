from __future__ import annotations

import wave
from pathlib import Path

import pytest

from core.asr.config import ASRConfig
from core.asr.exceptions import AudioProcessingError
from core.asr.preprocessor import AudioPreprocessor

av = pytest.importorskip("av", reason="needs the asr extra: pip install -e '.[asr]'")


def _write_wav(path: Path, channels: int = 2, sample_rate: int = 8_000, seconds: float = 0.2) -> None:
    frames = int(sample_rate * seconds)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(b"\x00\x00" * frames * channels)


def test_preprocessor_resamples_stereo_audio_to_mono_16khz(tmp_path: Path) -> None:
    source = tmp_path / "source.wav"
    _write_wav(source)

    with AudioPreprocessor().preprocess(source) as prepared:
        assert prepared.path != source
        assert prepared.duration_seconds == pytest.approx(0.2, abs=0.01)
        assert prepared.sample_rate == 16_000
        assert prepared.channels == 1
        with av.open(str(prepared.path)) as container:
            stream = next(stream for stream in container.streams if stream.type == "audio")
            frame = next(container.decode(stream))
            assert frame.sample_rate == 16_000
            assert len(frame.layout.channels) == 1
        converted_path = prepared.path
        assert converted_path.is_file()
    assert not converted_path.exists()
    assert source.is_file()


def test_preprocessor_accepts_audio_bytes(tmp_path: Path) -> None:
    source = tmp_path / "source.wav"
    _write_wav(source, channels=1, sample_rate=16_000)

    with AudioPreprocessor().preprocess(source.read_bytes()) as prepared:
        assert prepared.duration_seconds == pytest.approx(0.2, abs=0.01)


def test_preprocessor_reports_missing_empty_unsupported_and_corrupt_audio(
    tmp_path: Path,
) -> None:
    processor = AudioPreprocessor()
    with pytest.raises(AudioProcessingError, match="does not exist") as missing:
        processor.preprocess(tmp_path / "missing.wav")
    assert missing.value.code == "missing_file"

    empty = tmp_path / "empty.wav"
    empty.touch()
    with pytest.raises(AudioProcessingError) as empty_error:
        processor.preprocess(empty)
    assert empty_error.value.code == "empty_audio"

    unsupported = tmp_path / "message.txt"
    unsupported.write_text("not audio", encoding="utf-8")
    with pytest.raises(AudioProcessingError) as format_error:
        processor.preprocess(unsupported)
    assert format_error.value.code == "unsupported_format"

    corrupt = tmp_path / "corrupt.wav"
    corrupt.write_bytes(b"not a wav file")
    with pytest.raises(AudioProcessingError) as decode_error:
        processor.preprocess(corrupt)
    assert decode_error.value.code == "invalid_audio"


def test_preprocessor_enforces_configured_file_size_and_duration(tmp_path: Path) -> None:
    source = tmp_path / "source.wav"
    _write_wav(source, channels=1, sample_rate=8_000, seconds=0.2)

    size_limited = AudioPreprocessor(ASRConfig(max_file_size_bytes=10))
    with pytest.raises(AudioProcessingError) as size_error:
        size_limited.preprocess(source)
    assert size_error.value.code == "audio_too_large"

    time_limited = AudioPreprocessor(ASRConfig(max_duration_seconds=0.05))
    with pytest.raises(AudioProcessingError) as duration_error:
        time_limited.preprocess(source)
    assert duration_error.value.code == "audio_too_long"
