"""Local ASR for one utterance (the audio between the client's VAD start and end of speech).

Wraps `core.asr.ASRService` (PhoWhisper or Faster-Whisper, chosen by the `ASR_*` variables). The model is loaded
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

# Lines Whisper-family models invent on silence / noise (subtitle credits seen in their training data).
_HALLUCINATIONS = re.compile(
    r"(cảm ơn các bạn đã (theo dõi|xem)|hãy (subscribe|đăng ký) kênh|ghiền mì gõ|like và subscribe|"
    r"phụ đề (được thực hiện|bởi)|hẹn gặp lại các bạn)", re.IGNORECASE)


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


LIVE_MAX_NEW_TOKENS = 160  # an utterance is at most 30 s (client cap)


def token_cap(seconds: float) -> int:
    """Generated-token cap for one utterance: Vietnamese speech is ~5–6 PhoWhisper tokens / s; a short clip that
    decodes into a long run of dots stops early instead of running to the global cap (2.7 s clip: 34 s → seconds)."""
    return max(24, min(LIVE_MAX_NEW_TOKENS, int(seconds * 8) + 16))


def clean(text: str) -> str:
    """ASR text of one utterance, or "" when it is noise: invented credits, or runs of dots / punctuation."""
    text = re.sub(r"([.,!?…])\1{2,}", r"\1", text or "")
    text = re.sub(r"\s+", " ", text).strip(" .,…")
    letters = sum(ch.isalpha() for ch in text)
    return "" if letters < 2 or _HALLUCINATIONS.search(text) else text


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
            if hasattr(transcriber, "config") and getattr(transcriber.config, "backend", "") == "phowhisper":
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
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16_000)
            w.writeframes(b"\x00\x00" * 8_000)
        return await self.transcribe(buf.getvalue())
