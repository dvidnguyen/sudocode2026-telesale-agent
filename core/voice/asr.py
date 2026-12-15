"""Local ASR for one utterance (the audio between the client's VAD start and end of speech).

Wraps `core.asr.ASRService` (Whisper large-v3-turbo, configured by the `ASR_*` variables). The model is loaded
once, on the first utterance or by `warmup()`, and runs in a worker thread one utterance at a time.
"""

from __future__ import annotations

import asyncio
import io
import re
import threading
import time
import wave
from dataclasses import dataclass, replace

from core.asr.config import ASRConfig
from core.asr.service import ASRService

# Known subtitle-credit phrases that Whisper sometimes inserts at pauses. Keep the
# match bounded to the credit itself so speech immediately after it survives.
_HALLUCINATIONS = re.compile(
    r"(?:hãy\s+subscribe\s+cho\s+kênh\s+[^.!?\n]{1,100}?"
    r"để\s+không\s+bỏ\s+lỡ\s+những\s+video\s+hấp\s+dẫn|"
    r"hãy\s+đăng\s*ký\s+cho\s+kênh\s+[^.!?\n]{1,100}?"
    r"để\s+không\s+bỏ\s+lỡ\s+những\s+video\s+hấp\s+dẫn|"
    r"(?:hãy\s+)?(?:like\s+và\s+)?subscribe\s+cho\s+kênh\s+ghiền\s+mì\s+gõ|"
    r"(?:cho\s+kênh\s+|kênh\s+)?ghiền\s+mì\s+gõ|"
    r"cảm\s+ơn\s+các\s+bạn\s+đã\s+(?:theo\s+dõi(?:\s+video\s+của\s+chúng\s+tôi)?|xem)|"
    r"phụ\s+đề\s+(?:được\s+thực\s+hiện|bởi)|"
    r"hẹn\s+gặp\s+lại\s+các\s+bạn|"
    r"để\s+không\s+bỏ\s+lỡ\s+những\s+video\s+hấp\s+dẫn)"
    r"(?:[.!?…]+)?",
    re.IGNORECASE,
)

# Whisper may stop decoding in the middle of the familiar subtitle credit. The
# complete-phrase filter above intentionally leaves this out, so recognize only
# this specific credit as a trailing partial rather than dropping arbitrary
# incomplete customer speech.
_PARTIAL_HALLUCINATION = re.compile(
    r"(?:(?:hãy\s+subscribe\s+cho\s+kênh|hãy\s+đăng\s*ký\s+cho\s+kênh)\s+[^.!?\n]{1,100}?\s+)?"
    r"để\s+không\s+bỏ\s+lỡ\s+những\s+video\s+hấp(?:\s+d(?:ẫ(?:n)?)?)?\s*$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Heard:
    text: str  # "" when nothing usable was recognised
    asr_ms: int
    audio_s: float
    error: str | None = None


def wav_seconds(data: bytes) -> float:
    try:
        with wave.open(io.BytesIO(data)) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (wave.Error, EOFError):
        return 0.0


LIVE_MAX_NEW_TOKENS = 448  # an utterance is at most 30 s (client cap)


def token_cap(seconds: float) -> int:
    """Generated-token cap for one utterance: Vietnamese speech is ~5–6 Whisper tokens / s; a short clip that
    decodes into a long run of dots stops early instead of running to the global cap (2.7 s clip: 34 s → seconds)."""
    return max(24, min(LIVE_MAX_NEW_TOKENS, int(seconds * 8) + 16))


def clean(text: str) -> str:
    """ASR text of one utterance, or "" when it is noise: strips invented subtitle credits
    and removes runs of dots/punctuation while preserving valid speech sentences."""
    if not text:
        return ""
    # Strip hallucinated subtitle credit phrases/sentences instead of dropping the entire text
    cleaned = _HALLUCINATIONS.sub(" ", text)
    cleaned = _PARTIAL_HALLUCINATION.sub(" ", cleaned)
    cleaned = re.sub(r"([.,!?…])\1{2,}", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .,…")
    letters = sum(ch.isalpha() for ch in cleaned)
    return "" if letters < 2 else cleaned


class LiveASR:
    def __init__(self, config: ASRConfig | None = None, service: ASRService | None = None) -> None:
        self.config = config or ASRConfig.from_env()
        if self.config.max_new_tokens <= 0:
            self.config = replace(self.config, max_new_tokens=LIVE_MAX_NEW_TOKENS)
        self.service = service or ASRService(config=self.config)
        self._lock = threading.Lock()  # one utterance at a time on the shared model
        self.loaded = False

    def _run(self, data: bytes) -> Heard:
        started = time.perf_counter()
        seconds = wav_seconds(data)
        with self._lock:
            transcriber = self.service.transcriber
            if hasattr(transcriber, "config") and getattr(transcriber.config, "backend", "") == "whisper_turbo":
                transcriber.config = replace(transcriber.config, max_new_tokens=token_cap(seconds))
            result = self.service.transcribe(data)
        ms = round((time.perf_counter() - started) * 1000)
        if result.status != "success":
            return Heard("", ms, seconds, result.error.code if result.error else "asr_failed")
        self.loaded = True
        return Heard(clean(result.raw_text or ""), ms, seconds)

    async def transcribe(self, wav: bytes) -> Heard:
        return await asyncio.to_thread(self._run, wav)

    async def warmup(self) -> Heard:
        """Load the model with half a second of silence."""
        return await self.transcribe(warmup_wav())


def warmup_wav() -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16_000)
        w.writeframes(b"\x00\x00" * 8_000)
    return buf.getvalue()
