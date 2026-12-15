"""Offline Compose smoke only. Use one synthetic question, never an LLM or a real call."""

import asyncio
import io
import wave

import httpx

from adapters.factory import tts
from core.voice.config import VoiceConfig


async def main():
    voice = tts(VoiceConfig.from_env())
    try:
        pcm = await voice.cached("Tôi muốn hỏi về chính sách đổi trả sản phẩm.")
        if not pcm or len(pcm) % 2:
            raise RuntimeError("No PCM16 audio")
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav:
            wav.setnchannels(1)
            wav.setframerate(voice.sample_rate)
            wav.setsampwidth(2)
            wav.writeframes(pcm)
        async with httpx.AsyncClient(timeout=120) as client:
            reply = await client.post(
                "http://localhost:8080/console/asr/test",
                content=buffer.getvalue(),
                headers={"content-type": "audio/wav"},
            )
            reply.raise_for_status()
            heard = reply.json()
            if heard["error"] or not heard["text"]:
                raise RuntimeError(f"ASR smoke failed: {heard['error']}")
            print("PCM bytes", len(pcm), "ASR", heard["text"], heard["asr_ms"], "ms")
            results = await client.post(
                "http://rag:8013/query", json={"query": heard["text"], "top_k": 5}
            )
            results.raise_for_status()
            ids = [row["chunk_id"] for row in results.json()["rows"]]
            if not ids:
                raise RuntimeError("No matches")
            print("Matches", ids)
    finally:
        await voice.aclose()


if __name__ == "__main__":
    asyncio.run(main())
