from __future__ import annotations

import os
from pathlib import Path

import pytest

from core.asr.service import ASRService


@pytest.mark.skipif(
    os.getenv("RUN_ASR_MODEL_TEST") != "1" or not os.getenv("ASR_TEST_AUDIO"),
    reason="Set RUN_ASR_MODEL_TEST=1 and ASR_TEST_AUDIO to run pretrained-model integration.",
)
def test_pretrained_model_transcribes_configured_audio() -> None:
    result = ASRService().transcribe(Path(os.environ["ASR_TEST_AUDIO"]))

    assert result.status == "success"
    assert result.raw_text is not None
    assert result.language == "vi"
    assert result.metadata.get("model")
    assert result.metadata.get("inference_time_ms") is not None
