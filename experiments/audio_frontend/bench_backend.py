"""Speed and WER of the live ASR backends on single customer turns of the team's TTS sessions.

    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_backend.py [--turns 40]

Needs `whisper-server` on PATH, ASR_CPP_MODEL (ggml large-v3-turbo) and the transformers model of .env.voice.
Turns are cut at their true times (+0.2 s). The audio is clean TTS, not real callers.
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import time
from pathlib import Path

import httpx

from core.asr import evaluation_standards as es
from core.asr.config import ASRConfig
from core.voice.asr import LiveASR
from experiments.audio_frontend.bench_asr import cut, references
from simulator.audio.ground_truth import ASR_DIR

ROOT = Path(__file__).resolve().parents[2]
PORT = 8097


def voice_env() -> dict[str, str]:
    env = dict(os.environ)
    for line in (ROOT / ".env.voice").read_text(encoding="utf-8").splitlines():
        if line.startswith("ASR_"):
            key, value = line.split("=", 1)
            env[key] = value.strip('"')
    return env


def sample(n: int) -> list[tuple[bytes, str]]:
    """`n` customer turns, at most 4 per session, in manifest order."""
    refs, out = references(), []
    for line in (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(line)
        wav = ASR_DIR / m["wav"]
        if not wav.exists():
            continue
        turns = [t for t in m["turns"] if t["speaker"] == "C"][:4]
        for t in turns:
            idx = int(t["turn_id"].rsplit("T", 1)[1])
            text = refs[m["session_id"]].get(idx)
            if text:
                out.append((cut(wav, t["start"] - 0.2, t["end"] + 0.2), text))
        if len(out) >= n:
            break
    return out[:n]


def measure(env: dict[str, str], clips: list[tuple[bytes, str]]) -> dict:
    asr = LiveASR(ASRConfig.from_env(env))
    asr._run(clips[0][0])  # load
    refs, hyps, ms, errors, secs = [], [], [], 0, []
    for wav, ref in clips:
        heard = asr._run(wav)
        errors += bool(heard.error)
        refs.append(es.normalize_full(ref))
        hyps.append(es.normalize_full(heard.text))
        ms.append(heard.asr_ms)
        secs.append(heard.audio_s)
    words = [es.calculate_wer_details(r, h) for r, h in zip(refs, hyps)]
    total = sum(d["total_words"] for d in words)
    wrong = sum(d["substitutions"] + d["deletions"] + d["insertions"] for d in words)
    asr.service.transcriber.unload()
    ms_sorted = sorted(ms)
    return {"clips": len(clips), "median_audio_s": round(statistics.median(secs), 1), "wer_pct": round(100 * wrong / total, 1),
            "words": total, "median_ms": round(statistics.median(ms)), "p90_ms": ms_sorted[int(0.9 * (len(ms) - 1))],
            "max_ms": ms_sorted[-1], "errors": errors, "hyps": hyps, "refs": refs}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turns", type=int, default=40)
    ap.add_argument("--out", default=str(ROOT / "data" / "noise" / "bench" / "backend_results.json"))
    a = ap.parse_args()
    env = voice_env()
    clips = sample(a.turns)
    base = {**env, "ASR_BACKEND": "whisper_turbo", "ASR_CPP_URL": f"http://127.0.0.1:{PORT}"}
    results = {}
    results["transformers, prompt"] = measure({**base, "ASR_PROMPT_ENABLED": "true"}, clips)
    results["transformers, no prompt"] = measure({**base, "ASR_PROMPT_ENABLED": "false"}, clips)
    server = subprocess.Popen(["whisper-server", "-m", env["ASR_CPP_MODEL"], "-l", "vi", "-bs", "1", "-bo", "1", "-sns",
                               "--host", "127.0.0.1", "--port", str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            try:
                httpx.get(f"http://127.0.0.1:{PORT}/", timeout=1)
                break
            except httpx.HTTPError:
                time.sleep(1)
        cpp = {**base, "ASR_BACKEND": "whisper_cpp"}
        results["whisper.cpp, full context"] = measure({**cpp, "ASR_CPP_AUDIO_CTX": "0"}, clips)
        results["whisper.cpp, 768 up to 14 s"] = measure({**cpp, "ASR_CPP_AUDIO_CTX": "768"}, clips)
    finally:
        server.terminate()
        server.wait(timeout=20)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, r in results.items():
        print(name, {k: v for k, v in r.items() if k not in ("hyps", "refs")})


if __name__ == "__main__":
    main()
