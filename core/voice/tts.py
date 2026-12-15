"""Client of the VieNeu-TTS streaming server (OpenAI-compatible `POST /v1/audio/speech`, raw PCM s16le mono).

VieNeu runs in its own venv / process (`../VieNeu-TTS`, `python -m apps.openai_speech`), so the agent's venv does
not need its dependencies. Fixed lines (pickup, hold, ...) are cached whole after their first synthesis.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import AsyncIterator

import httpx

from core.voice.config import VoiceConfig


class TTSUnavailable(RuntimeError):
    """The TTS server did not answer; the call goes on in text."""


class VieneuTTS:
    def __init__(self, config: VoiceConfig, client: httpx.AsyncClient | None = None, cache_size: int = 64) -> None:
        self.config = config
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(config.tts_timeout_s, connect=3.0))
        self._cache: OrderedDict[str, bytes] = OrderedDict()
        self._cache_size = cache_size

    @property
    def sample_rate(self) -> int:
        return self.config.tts_sample_rate

    def speech_body(self, text: str) -> dict:
        return {"model": "vieneu-v3-turbo", "input": text, "voice": self.config.tts_voice,
                "response_format": "pcm", "sample_rate": self.config.tts_sample_rate}

    async def stream(self, text: str) -> AsyncIterator[bytes]:
        """PCM16 chunks (even length) as the server produces them."""
        body = self.speech_body(text)
        try:
            async with self._client.stream("POST", f"{self.config.tts_url}/v1/audio/speech", json=body) as res:
                if res.status_code != 200:
                    raise TTSUnavailable(f"tts http {res.status_code}")
                carry = b""
                async for chunk in res.aiter_bytes():
                    data = carry + chunk
                    cut = len(data) - len(data) % 2
                    carry = data[cut:]
                    if cut:
                        yield data[:cut]
        except httpx.HTTPError as exc:
            raise TTSUnavailable(type(exc).__name__) from exc

    async def cached(self, text: str) -> bytes:
        """Whole audio of a fixed line, synthesized once."""
        if text in self._cache:
            self._cache.move_to_end(text)
            return self._cache[text]
        audio = b"".join([chunk async for chunk in self.stream(text)])
        self._cache[text] = audio
        if len(self._cache) > self._cache_size:
            self._cache.popitem(last=False)
        return audio

    async def health(self) -> dict:
        try:
            res = await self._client.get(f"{self.config.tts_url}/health", timeout=2.0)
            return {"ok": res.status_code == 200, **(res.json() if res.status_code == 200 else {})}
        except (httpx.HTTPError, ValueError) as exc:
            return {"ok": False, "error": type(exc).__name__}

    async def aclose(self) -> None:
        await self._client.aclose()
