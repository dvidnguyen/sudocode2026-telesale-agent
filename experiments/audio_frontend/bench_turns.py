"""End-to-end voice turns against a running local stack (`bash scripts/run_voice.sh`), caller audio paced in real time.

    .venv/bin/python experiments/audio_frontend/bench_turns.py --label new

Caller lines are synthesized once by the local TTS (not real callers), streamed to `WS /calls/{id}/voice/stream`.
Lines only ask for information. The call is not ended, so no end-of-call memory is written. Needs AUTH_REQUIRED off.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

import httpx
import numpy as np
import websockets
from scipy.signal import resample_poly

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "noise" / "bench" / "turns"
API, TTS = "127.0.0.1:8000", "http://127.0.0.1:8011"
# A list is one caller turn with a pause inside it (shorter than the 0.7 s that closes a turn).
LINES: list = [
    "alo em ơi",
    "chị muốn hỏi máy lọc không khí cho phòng ngủ",
    "con AirPure Y giá bao nhiêu em",
    "còn hàng không em",
    ["ủa nhưng mà", "chị chưa nghe rõ giá em nói lại đi"],
    "ừ để chị suy nghĩ thêm nha",
    "máy đó chạy có ồn không em",
    "bảo hành máy này bao lâu vậy em",
    "nhà chị phòng khoảng hai mươi lăm mét vuông, có em bé nhỏ, ban đêm ngủ hay bị nghẹt mũi, chị muốn loại chạy êm, "
    "dễ thay lõi lọc, tiền điện không tốn nhiều, em tư vấn giúp chị coi loại nào hợp nha",
    "dạ cảm ơn em nha",
]
PAUSE_S, STEP_S, SR = 0.5, 0.1, 16000


async def speak(client: httpx.AsyncClient, text: str) -> np.ndarray:
    res = await client.post(f"{TTS}/v1/audio/speech", json={"model": "vieneu-v3-turbo", "input": text, "voice": "Đoan Trang",
                                                            "response_format": "pcm", "sample_rate": 48000})
    res.raise_for_status()
    x = np.frombuffer(res.content[: len(res.content) // 2 * 2], "<i2").astype(np.float32) / 32768
    x = resample_poly(x, 1, 3).astype(np.float32)
    loud = np.flatnonzero(np.abs(x) > 0.02)
    return x[loud[0]: loud[-1] + 1] if len(loud) else x  # the file ends where the voice ends


async def caller_audio(client: httpx.AsyncClient) -> list[np.ndarray]:
    OUT.mkdir(parents=True, exist_ok=True)
    out = []
    for i, line in enumerate(LINES):
        cache = OUT / f"line{i:02d}.npy"
        if not cache.exists():
            parts = [await speak(client, p) for p in (line if isinstance(line, list) else [line])]
            gap = np.zeros(int(PAUSE_S * SR), np.float32)
            np.save(cache, np.concatenate([v for p in parts for v in (p, gap)][:-1]))
        out.append(np.load(cache))
    return out


async def one_turn(ws, audio: np.ndarray) -> dict:
    """Send the line then silence in real time until every turn the server opened has ended."""
    rng = np.random.default_rng(0)
    events, sent_end = [], None

    async def feed() -> None:
        nonlocal sent_end
        x = np.concatenate([np.zeros(SR // 2, np.float32), audio])
        step, t0, i = int(STEP_S * SR), time.perf_counter(), 0
        while True:
            chunk = x[i * step: (i + 1) * step]
            if len(chunk) < step:
                chunk = np.concatenate([chunk, np.zeros(step - len(chunk), np.float32)])
            chunk = chunk + 0.002 * rng.standard_normal(step).astype(np.float32)
            await ws.send((np.clip(chunk, -1, 1) * 32767).astype("<i2").tobytes())
            i += 1
            if sent_end is None and i * step >= len(x):
                sent_end = time.perf_counter()
            await asyncio.sleep(max(0.0, t0 + i * STEP_S - time.perf_counter()))

    feeder = asyncio.create_task(feed())
    first_audio, opened, closed = None, 0, 0
    try:
        async with asyncio.timeout(90):
            while not (opened and closed >= opened and sent_end):
                e = json.loads(await ws.recv())
                events.append(e)
                opened += e["type"] == "turn_start"
                closed += e["type"] == "turn_end"
                if e["type"] == "audio" and first_audio is None and sent_end:
                    first_audio = time.perf_counter()
    finally:
        feeder.cancel()
    done = [e["latency"] for e in events if e["type"] == "done"]
    says = [(e["kind"], e["text"]) for e in events if e["type"] == "say"]
    return {
        "heard": " | ".join(e["text"] for e in events if e["type"] == "transcript"),
        "said": says, "turns": opened,
        "errors": [e for e in events if e["type"] in ("error", "tts_error")],
        "latency": done[0] if done else {},
        "client_ttfa_ms": round((first_audio - sent_end) * 1000) if first_audio and sent_end else None,
    }


async def main_async(label: str) -> None:
    async with httpx.AsyncClient(timeout=60) as client:
        audio = await caller_audio(client)
        res = await client.post(f"http://{API}/calls", json={"identity": {"phone": "0951000222"}})
        res.raise_for_status()
        sid = res.json()["session_id"]
    rows = []
    async with websockets.connect(f"ws://{API}/calls/{sid}/voice/stream?sr={SR}", max_size=None) as ws:
        for line, x in zip(LINES, audio):
            row = {"line": " … ".join(line) if isinstance(line, list) else line, "audio_s": round(len(x) / SR, 1),
                   **await one_turn(ws, x)}
            rows.append(row)
            lat = row["latency"]
            print(f"asr={lat.get('asr_ms')} early={lat.get('asr_early', False)} ttfa={lat.get('ttfa_ms')} "
                  f"content={lat.get('ttfa_content_ms')} turns={row['turns']} errors={len(row['errors'])} | {row['line'][:50]}\n"
                  f"   heard: {row['heard'][:160]}\n   said:  {' '.join(t for _, t in row['said'])[:200]}", flush=True)
            await asyncio.sleep(1.0)
    (OUT / f"{label}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    for key in ("asr_ms", "ttfa_ms", "ttfa_content_ms"):
        values = [r["latency"][key] for r in rows if r["latency"].get(key) is not None]
        if values:
            print(f"{label}: median {key} {statistics.median(values):.0f} (n={len(values)}, max {max(values)})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", required=True)
    asyncio.run(main_async(ap.parse_args().label))


if __name__ == "__main__":
    main()
