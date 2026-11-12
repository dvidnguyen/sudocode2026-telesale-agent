from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from core.asr.evaluate import evaluate_asr_dataset
from core.asr.schemas import ASRErrorInfo, ASRResult


def test_asr_evaluation_uses_only_explicit_audio_reference_pairs(
    tmp_path: Path, monkeypatch
) -> None:
    dataset = tmp_path / "pairs.json"
    dataset.write_text(
        json.dumps(
            {
                "samples": [
                    {"audio": "one.wav", "reference": "Xin chào!"},
                    {"audio": "two.wav", "reference": "Tạm biệt"},
                ]
            }
        ),
        encoding="utf-8",
    )

    class FakeService:
        def __init__(self, config=None):
            self.config = config

        def transcribe(self, audio_path):
            if Path(audio_path).name == "one.wav":
                return ASRResult(
                    "success",
                    "xin chào",
                    "vi",
                    metadata={"inference_time_ms": 25.0},
                )
            return ASRResult(
                "error",
                None,
                None,
                error=ASRErrorInfo("invalid_audio", "invalid"),
            )

    monkeypatch.setattr("core.asr.evaluate.ASRService", FakeService)

    report = evaluate_asr_dataset(dataset)

    assert report["sample_count"] == 2
    assert report["successful_count"] == 1
    assert report["failure_count"] == 1
    assert report["failure_rate"] == 0.5
    assert report["wer"] == 0
    assert report["cer"] == 0
    assert report["mean_inference_time_ms"] == 25


def test_asr_evaluation_rejects_missing_transcript_pairs(tmp_path: Path) -> None:
    dataset = tmp_path / "empty.json"
    dataset.write_text('{"samples": []}', encoding="utf-8")

    try:
        evaluate_asr_dataset(dataset)
    except ValueError as exc:
        assert "non-empty" in str(exc)
    else:
        raise AssertionError("Expected empty ASR evaluation data to be rejected.")
