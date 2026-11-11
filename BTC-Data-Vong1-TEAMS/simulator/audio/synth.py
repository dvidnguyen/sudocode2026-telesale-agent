"""TTS each turn's spoken_text with ZeroTTS and join a session into one mono WAV.

Runs in the zero-tts venv (no project imports):
    ../zero-tts/.venv/bin/python BTC-Data-Vong1-TEAMS/simulator/audio/synth.py --sessions S011 S004

Output: data/asr_team/audio/<session>.wav (48 kHz, git-ignored) and one line per session in
data/asr_team/manifest.jsonl with voices and per-turn start/end seconds.
"""

from __future__ import annotations

import argparse
import json
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from zerotts import ZeroTTS, __version__ as zerotts_version
from zerotts.chunking import chunk_text, clean_segment_punctuation, normalize_punctuation

DATA_ROOT = Path(__file__).resolve().parents[2] / "data"
DEV_DIR = DATA_ROOT / "dev"
ASR_DIR = DATA_ROOT / "asr_team"  # same layout as BTC asr/: ground_truth.json + audio/
WAV_DIR = ASR_DIR / "audio"
MANIFEST = ASR_DIR / "manifest.jsonl"

LEAD_SEC = 0.4           # silence before the first turn
CHUNK_GAP_SEC = 0.15     # silence between sentence chunks inside one turn
TURN_GAP_SEC = (0.35, 0.8)  # random pause between speakers


def synth_turn(tts: ZeroTTS, text: str, voice: str) -> np.ndarray:
    """One turn as float32 mono; long turns are split into sentence chunks first."""
    gap = np.zeros(int(CHUNK_GAP_SEC * tts.sample_rate), dtype=np.float32)
    parts: list[np.ndarray] = []
    for seg in chunk_text(normalize_punctuation(text), max_chunk_sec=12.0):
        seg = clean_segment_punctuation(seg)
        if not seg:
            continue
        if parts:
            parts.append(gap)
        parts.append(tts.synthesize(seg, voice=voice).reshape(-1).astype(np.float32))
    return np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)


def synth_session(tts: ZeroTTS, session_id: str) -> dict:
    """Write <session>.wav and return its manifest record."""
    path = next(DEV_DIR.glob(f"*/{session_id}.json"))
    session = json.loads(path.read_text(encoding="utf-8"))
    voices = session.get("audio")
    if not voices:
        raise SystemExit(f"{session_id}: no spoken_text yet, run simulator.audio.spoken first")
    seed = zlib.crc32(session_id.encode())
    rng = np.random.default_rng(seed)
    np.random.seed(seed % 2**32)  # ZeroTTS samples with the global numpy RNG
    sr = tts.sample_rate

    audio = [np.zeros(int(LEAD_SEC * sr), dtype=np.float32)]
    cursor = LEAD_SEC
    turns, t0 = [], time.perf_counter()
    for turn in session["turns"]:
        if not turn.get("spoken_text"):
            continue
        if len(turns):
            pause = np.zeros(int(rng.uniform(*TURN_GAP_SEC) * sr), dtype=np.float32)
            audio.append(pause)
            cursor += len(pause) / sr
        role = "agent" if turn["speaker"] == "A" else "customer"
        wav = synth_turn(tts, turn["spoken_text"], voices[role]["voice"])
        audio.append(wav)
        start, cursor = cursor, cursor + len(wav) / sr
        turns.append({"turn_id": turn["turn_id"], "speaker": turn["speaker"], "voice": voices[role]["voice"],
                      "start": round(start, 3), "end": round(cursor, 3)})
    audio.append(np.zeros(int(LEAD_SEC * sr), dtype=np.float32))
    full = np.concatenate(audio)
    peak = float(np.max(np.abs(full))) if full.size else 0.0
    if peak > 0.99:
        full = full * (0.99 / peak)

    WAV_DIR.mkdir(parents=True, exist_ok=True)
    wav_path = WAV_DIR / f"{session_id}.wav"
    tts.save_audio(full[None, :], str(wav_path))
    gen = time.perf_counter() - t0
    duration = len(full) / sr
    return {
        "session_id": session_id, "journey_id": session["journey_id"], "region": session["region"],
        "wav": str(wav_path.relative_to(ASR_DIR)), "sample_rate": sr, "duration_sec": round(duration, 2),
        "agent": voices["agent"], "customer": voices["customer"], "turns": turns,
        "tts": {"engine": "zerotts", "version": zerotts_version, "seed": seed},
        "gen_sec": round(gen, 1), "rtf": round(gen / duration, 2),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


def write_manifest(records: list[dict]) -> None:
    """Replace this run's sessions in manifest.jsonl, keep the others."""
    keep = {}
    if MANIFEST.exists():
        for line in MANIFEST.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                keep[rec["session_id"]] = rec
    for rec in records:
        keep[rec["session_id"]] = rec
    MANIFEST.write_text("".join(json.dumps(keep[k], ensure_ascii=False) + "\n" for k in sorted(keep)), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sessions", nargs="+", required=True)
    ap.add_argument("--model", default=str(Path(__file__).resolve().parents[4] / "zero-tts" / "models" / "ZeroTTS"))
    a = ap.parse_args()
    tts = ZeroTTS.from_pretrained(a.model)
    records = []
    for sid in a.sessions:
        rec = synth_session(tts, sid)
        records.append(rec)
        write_manifest([rec])
        print(f"{sid}: {rec['duration_sec']}s audio, {len(rec['turns'])} turns, RTF {rec['rtf']}", flush=True)
    total = sum(r["duration_sec"] for r in records)
    print(f"total {total / 60:.1f} min over {len(records)} sessions")


if __name__ == "__main__":
    main()
