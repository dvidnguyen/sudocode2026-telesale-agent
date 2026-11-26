"""Voice latency over the real gateway: TTFA p95 and two calls at once (đề C.2 M2, BTC eval/huong-dan-do-latency.md).

    bash scripts/run_voice.sh --no-ui                                     # gateway + ASR + TTS, another terminal
    .venv/bin/python -m eval.runners.run_voice --out eval/runs/<date>-voice --turns 110
    .venv/bin/python -m eval.runners.run_voice --out eval/runs/<date>-voice-2 --turns 110 --calls 2

Replays the customer's own utterances of the team's audio (data/asr_team, cut by `segments.json`) through
`POST /calls/{id}/voice/turn`, one call per session, `--calls` sessions at a time. The customer speaks in real time:
the next utterance is sent after the agent's audio would have been heard. TTFA is measured by the backend from the
request and adds `--lag-ms`, the silence the browser's VAD waits for before it sends (`ui/lib/voice/mic.ts`). BTC: at
least 100 turns, the first 3 dropped. Writes `turns.jsonl` (one row per turn) and `report.json`. This measures
latency only; it does not score what the ASR heard.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import io
import json
import math
import platform
import time
import wave
from datetime import datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
ASR_DIR = ROOT / "data" / "asr_team"
WARMUP_TURNS = 3
MIN_TURNS = 100
TTFA_LIMIT_MS = 2500


def percentile(values: list[float], q: float) -> float | None:
    """Nearest rank, like the repo's other latency reports."""
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q / 100 * len(ordered)) - 1)]


def cut(path: Path, start: float, end: float) -> bytes:
    """One utterance of a WAV file as a WAV (same rate)."""
    with wave.open(str(path)) as w:
        rate = w.getframerate()
        w.setpos(min(w.getnframes(), int(start * rate)))
        frames = w.readframes(max(0, int((end - start) * rate)))
        buf = io.BytesIO()
        with wave.open(buf, "wb") as out:
            out.setnchannels(w.getnchannels())
            out.setsampwidth(w.getsampwidth())
            out.setframerate(rate)
            out.writeframes(frames)
    return buf.getvalue()


def utterances(session: str, root: Path = ASR_DIR) -> list[tuple[float, float]]:
    segments = json.loads((root / "audio" / f"{session}.segments.json").read_text(encoding="utf-8"))["segments"]
    return [(s["start"], s["end"]) for s in segments if s["speaker"] == "C"]


def summary(rows: list[dict], calls: int) -> dict:
    """p50 / p95 of the turns that count (warm-up dropped, unclear audio and TTS failures apart)."""
    counted = [r for r in rows if not r["warmup"]]
    heard = [r for r in counted if r.get("ttfa_ms") is not None and not r.get("unclear")]
    stats = lambda key: {"p50": percentile([r[key] for r in heard if r.get(key) is not None], 50),  # noqa: E731
                         "p95": percentile([r[key] for r in heard if r.get(key) is not None], 95)}
    ttfa = stats("ttfa_ms")
    return {"calls_at_once": calls, "turns": len(rows), "counted": len(counted), "with_audio": len(heard),
            "unclear": sum(bool(r.get("unclear")) for r in counted), "errors": sum(bool(r.get("error")) for r in counted),
            "ttfa_ms": ttfa, "ttfa_content_ms": stats("ttfa_content_ms"), "asr_ms": stats("asr_ms"),
            "enough_turns": len(heard) >= MIN_TURNS,
            "pass": bool(ttfa["p95"] is not None and ttfa["p95"] <= TTFA_LIMIT_MS and len(heard) >= MIN_TURNS)}


async def one_turn(client: httpx.AsyncClient, call_id: str, wav: bytes, lag_ms: int) -> dict:
    row: dict = {"error": None, "unclear": False, "audio_s": 0.0}
    headers = {"content-type": "audio/wav", "x-speech-end-lag-ms": str(lag_ms)}
    async with client.stream("POST", f"/calls/{call_id}/voice/turn", content=wav, headers=headers) as res:
        res.raise_for_status()
        async for line in res.aiter_lines():
            if not line.startswith("data: "):
                continue
            ev = json.loads(line[6:])
            if ev["type"] == "transcript" and not ev.get("queued"):
                row["unclear"] = not ev["text"]
            elif ev["type"] == "audio":
                row["audio_s"] += len(base64.b64decode(ev["pcm"])) / 2 / ev["sr"]
            elif ev["type"] in ("error", "tts_error"):
                row["error"] = ev.get("error") or ev.get("message")
            elif ev["type"] == "done":
                row.update({k: ev["latency"].get(k) for k in ("asr_ms", "ttfa_ms", "ttfa_content_ms")})
    return row


async def run(args) -> dict:
    manifest = [json.loads(x) for x in (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if x]
    queue = [m["session_id"] for m in manifest if (ASR_DIR / "audio" / f"{m['session_id']}.wav").exists()]
    rows: list[dict] = []

    async def worker(client: httpx.AsyncClient) -> None:
        while queue and len(rows) < args.turns:
            session = queue.pop(0)
            started = (await client.post("/calls", json={"identity": {"phone": args.phone}, "on": args.on})).raise_for_status()
            call_id = started.json()["session_id"]
            for start, end in utterances(session):
                if len(rows) >= args.turns:
                    break
                wav = cut(ASR_DIR / "audio" / f"{session}.wav", start, end)
                await asyncio.sleep(end - start)  # the customer speaks in real time
                t0 = time.perf_counter()
                row = await one_turn(client, call_id, wav, args.lag_ms)
                row |= {"session": session, "utterance_s": round(end - start, 2), "warmup": len(rows) < WARMUP_TURNS}
                rows.append(row)
                print(f"{len(rows):>3} {session} ttfa={row.get('ttfa_ms')} asr={row.get('asr_ms')} {row['error'] or ''}", flush=True)
                await asyncio.sleep(max(0.0, row["audio_s"] - (time.perf_counter() - t0)))  # the agent is heard

    async with httpx.AsyncClient(base_url=args.url, timeout=180) as client:
        health = (await client.get("/voice/health")).raise_for_status().json()
        if not health["asr"]["loaded"]:
            raise SystemExit("ASR chưa nạp: POST /voice/warmup rồi đợi /voice/health báo loaded")
        await asyncio.gather(*(worker(client) for _ in range(args.calls)))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "turns.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    report = {"at": datetime.now().isoformat(timespec="seconds"), "health": health, "lag_ms": args.lag_ms,
              "machine": {"system": platform.platform(), "cpu": platform.processor()}, **summary(rows, args.calls)}
    (args.out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--turns", type=int, default=MIN_TURNS + 10)
    ap.add_argument("--calls", type=int, default=1, help="sessions at a time")
    ap.add_argument("--lag-ms", type=int, default=700, help="silence the browser waits for before sending")
    ap.add_argument("--phone", default="0900000000", help="caller id of the measured calls (not in the CRM)")
    ap.add_argument("--on", default="2026-10-15")
    report = asyncio.run(run(ap.parse_args()))
    print(json.dumps({k: v for k, v in report.items() if k != "health"}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
