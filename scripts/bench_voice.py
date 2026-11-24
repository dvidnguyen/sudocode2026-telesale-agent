"""Measure ASR and TTS speed on this machine with the config in .env.voice, to pick a --profile.

Usage (after setup_voice.sh, TTS server up — run_voice.sh starts it):
    .venv/bin/python scripts/bench_voice.py [--wav FILE]

Without --wav the test sentences are synthesized by the TTS server, then fed to the ASR. Prints TTS first-chunk
latency and real-time factor, ASR time per utterance and what that leaves of the 2.5 s TTFA budget (M2).
No audio leaves the machine.
"""

from __future__ import annotations

import argparse
import asyncio
import io
import os
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

SENTENCES = [
    "Dạ, em kiểm tra giá cho chị ngay ạ.",
    "Anh cho em hỏi máy lọc không khí e pia y giá bao nhiêu, còn hàng màu trắng không em, giao về quận ba được không?",
]
ENDPOINT_MS = 700  # silence the browser VAD waits before ending the turn (ui/lib/voice/mic.ts)


def load_env_voice() -> None:
    path = ROOT / ".env.voice"
    if not path.exists():
        sys.exit("Chưa có .env.voice: chạy bash scripts/setup_voice.sh trước")
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"'))


def to_wav16k(pcm: bytes, rate: int) -> bytes:
    import numpy as np

    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    n = int(len(x) * 16000 / rate)
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(y.tobytes())
    return buf.getvalue()


async def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--wav", type=Path, help="a 16 kHz mono WAV utterance to use instead of synthesized speech")
    args = ap.parse_args()
    load_env_voice()

    from core.voice.asr import LiveASR
    from core.voice.config import VoiceConfig
    from core.voice.tts import TTSUnavailable, VieneuTTS

    cfg = VoiceConfig.from_env()
    print(f"ASR {os.environ.get('ASR_BACKEND')} · {Path(os.environ.get('ASR_MODEL_NAME', '?')).name} · "
          f"device {os.environ.get('ASR_DEVICE')} | TTS {os.environ.get('VOICE_TTS')} "
          f"{os.environ.get('VIENEU_BACKEND')} {os.environ.get('VIENEU_PRECISION')}")

    utterances: list[tuple[str, bytes]] = []
    if os.environ.get("VOICE_TTS", "vieneu") != "none":
        tts = VieneuTTS(cfg)
        print("\nTTS (chunk đầu · tổng · độ dài audio · RTF)")
        try:
            for text in SENTENCES:
                t0, first, pcm = time.perf_counter(), None, b""
                async for chunk in tts.stream(text):
                    first = first or time.perf_counter() - t0
                    pcm += chunk
                total, dur = time.perf_counter() - t0, len(pcm) / 2 / cfg.tts_sample_rate
                print(f"  {first * 1000:6.0f} ms · {total:5.2f} s · {dur:4.1f} s · RTF {total / dur:.2f}")
                utterances.append((text, to_wav16k(pcm, cfg.tts_sample_rate)))
        except TTSUnavailable as exc:
            print(f"  TTS không chạy ({exc}): bật bằng bash scripts/run_voice.sh --no-ui")
        await tts.aclose()
    if args.wav:
        utterances = [(args.wav.name, args.wav.read_bytes())]
    if not utterances:
        sys.exit("Không có audio để đo ASR: bật TTS hoặc truyền --wav")

    asr = LiveASR()
    t0 = time.perf_counter()
    await asr.warmup()
    print(f"\nASR nạp model: {time.perf_counter() - t0:.1f} s")
    print("ASR (độ dài câu · thời gian · RTF · còn lại cho LLM + TTS trong 2,5 s)")
    for text, wav in utterances:
        heard = await asr.transcribe(wav)
        left = 2500 - ENDPOINT_MS - heard.asr_ms
        print(f"  {heard.audio_s:4.1f} s · {heard.asr_ms:5d} ms · RTF {heard.asr_ms / 1000 / max(heard.audio_s, 0.1):.2f} · "
              f"{left:5d} ms | {heard.text[:70]}")
    print("\nGợi ý: 'còn lại' < 1000 ms → thử --profile cpu / cpu-low hoặc --device khác (docs/architecture/voice/voicestream/kien-truc.md mục 4)")


if __name__ == "__main__":
    asyncio.run(main())
