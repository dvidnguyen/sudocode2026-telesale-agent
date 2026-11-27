"""Whisper large-v3-turbo through a local whisper.cpp server (`whisper-server`, Metal / CUDA / CPU)."""

from __future__ import annotations

import re
import uuid
from time import perf_counter
from typing import Sequence

import httpx

from core.asr.config import ASRConfig
from core.asr.preprocessor import PreparedAudio
from core.asr.schemas import ASRErrorInfo, ASRResult, TranscriptSegment
from core.asr.transcriber import BaseTranscriber

# Encoder positions are 20 ms each (1500 = 30 s). A short clip needs only part of them, which halves the encode time;
# audio past the context is dropped without an error, so longer clips get the full context.
SHORT_CTX = 768  # 15.36 s
SHORT_MAX_SECONDS = 14.0
# Non-speech notes whisper.cpp writes, e.g. "[BLANK_AUDIO]", "(tiếng nhạc)".
_NOTES = re.compile(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*")


def audio_ctx(seconds: float, short_ctx: int = SHORT_CTX) -> int:
    """Context for one clip; 0 = full."""
    return short_ctx if short_ctx > 0 and seconds <= SHORT_MAX_SECONDS else 0  # 0 = full


class WhisperCppTranscriber(BaseTranscriber):
    def __init__(self, config: ASRConfig, client: httpx.Client | None = None) -> None:
        self.config = config
        self._client = client or httpx.Client(timeout=httpx.Timeout(60.0, connect=3.0))

    def transcribe(self, audio: PreparedAudio, context_terms: Sequence[str] | None = None) -> ASRResult:
        started = perf_counter()
        ctx = audio_ctx(audio.duration_seconds, self.config.cpp_audio_ctx)
        data = {"language": self.config.language, "response_format": "json", "audio_ctx": str(ctx),
                "no_timestamps": "true"}
        try:
            res = self._client.post(f"{self.config.cpp_url}/inference", data=data,
                                    files={"file": (f"{uuid.uuid4().hex}.wav", audio.path.read_bytes(), "audio/wav")})
            res.raise_for_status()
            text = res.json()["text"]
        except (httpx.HTTPError, OSError, KeyError, ValueError) as exc:
            return ASRResult(status="error", raw_text=None, language=None, error=ASRErrorInfo(
                "inference_failed", f"whisper.cpp server {self.config.cpp_url}: {type(exc).__name__}"))
        text = " ".join(_NOTES.sub(" ", text).split())
        elapsed_ms = (perf_counter() - started) * 1_000
        segments = (TranscriptSegment(0.0, audio.duration_seconds, text),) if text else ()
        return ASRResult(status="success", raw_text=text, language=self.config.language, segments=segments,
                         metadata={"backend": "whisper_cpp", "model": self.config.model_name, "audio_ctx": ctx,
                                   "duration_seconds": audio.duration_seconds, "inference_time_ms": elapsed_ms})
