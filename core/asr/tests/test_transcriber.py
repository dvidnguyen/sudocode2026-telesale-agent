from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from core.asr.config import ASRConfig
from core.asr.preprocessor import PreparedAudio
from core.asr.transcriber import FasterWhisperTranscriber


def _prepared_audio(tmp_path: Path) -> PreparedAudio:
    path = tmp_path / "prepared.wav"
    path.write_bytes(b"test")
    return PreparedAudio(path, 1.25, 16_000, 1, path)


def test_transcriber_returns_unmodified_raw_model_text_and_reuses_model(
    tmp_path: Path, monkeypatch
) -> None:
    created = []

    class FakeModel:
        def transcribe(self, audio_path, **kwargs):
            assert audio_path.endswith("prepared.wav")
            assert kwargs["language"] == "vi"
            assert kwargs["task"] == "transcribe"
            return iter(
                [
                    SimpleNamespace(start=0.0, end=0.4, text=" Em muốn "),
                    SimpleNamespace(start=0.4, end=1.0, text="MUA 2 sản phẩm! "),
                ]
            ), SimpleNamespace(language="vi")

    monkeypatch.setattr(
        "core.asr.transcriber._create_model",
        lambda config: created.append(config) or FakeModel(),
    )
    transcriber = FasterWhisperTranscriber(ASRConfig(model_name="base"))
    audio = _prepared_audio(tmp_path)

    first = transcriber.transcribe(audio)
    second = transcriber.transcribe(audio)

    assert first.status == "success"
    assert first.raw_text == " Em muốn MUA 2 sản phẩm! "
    assert [segment.start for segment in first.segments] == [0.0, 0.4]
    assert first.segments[0].text == " Em muốn "
    assert first.metadata["model"] == "base"
    assert "normalized_text" not in first.to_dict()
    assert second.raw_text == first.raw_text
    assert len(created) == 1


def test_transcriber_returns_structured_model_load_and_inference_errors(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(
        "core.asr.transcriber._create_model",
        lambda config: (_ for _ in ()).throw(RuntimeError("load failed")),
    )
    load_result = FasterWhisperTranscriber().transcribe(_prepared_audio(tmp_path))
    assert load_result.status == "error"
    assert load_result.error is not None
    assert load_result.error.code == "model_load_failed"
    assert load_result.raw_text is None

    class BrokenModel:
        def transcribe(self, *args, **kwargs):
            raise RuntimeError("CUDA out of memory")

    monkeypatch.setattr("core.asr.transcriber._create_model", lambda config: BrokenModel())
    inference_result = FasterWhisperTranscriber().transcribe(_prepared_audio(tmp_path))
    assert inference_result.status == "error"
    assert inference_result.error is not None
    assert inference_result.error.code == "out_of_memory"
