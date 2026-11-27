"""A folder of dialogue recordings → BTC's hypotheses.json (what `reference_eval.py --asr <dir>` reads).

    PYTHONPATH=. python -m eval.runners.asr_hypotheses --asr-dir data/asr_btc
    python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios <dir> --trace full.jsonl --asr data/asr_btc

Reads <asr-dir>/audio/<id>.wav (or .m4a, .mp3, ...; `--audio` for another folder) and, when there is a ground_truth.json, only
the dialogues listed in it (its `reference_date` dates relative days). Writes <asr-dir>/hypotheses.json:
{"<id>": {"text", "entities"}}. Nothing of the ground truth reaches the ASR.

Steps, the same the voice channel takes: split the recording on silence into utterances of at most 28 s (BTC asks readers to
pause about a second between turns; one long file makes Whisper invent subtitle credits and loop) → core.asr with the ASR_*
settings (environment, then .env.voice) and the live token cap → core.voice.asr.clean → text = TN (numbers in words),
entities = eval.runners.asr_entities (rules + one LLM call for BTC's other keys; `--entities rules` = rules only),
one value per key.
No speakers are guessed, so `turns` is left out: diarization and per-turn entities are not scored.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import time
import wave
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

ROOT = Path(__file__).resolve().parents[2]
RATE = 16_000
FRAME_S = 0.02
# Split settings: chosen on the turn boundaries of the 45 team pairs (no ASR, never D01–D04) for the least speech lost, then
# the fewest turns cut in two; then frozen. Two turns in one utterance cost nothing, lost speech does.
K = 0.15  # threshold between the noise floor (0) and the speech level (1)
MIN_GAP_S = 0.6  # a pause this long ends an utterance
MIN_SPEECH_S = 0.12
PAD_S = 0.2
MAX_S = 28.0
EXTENSIONS = {".wav", ".m4a", ".mp3", ".flac", ".ogg", ".aac", ".webm"}
REFERENCE_DATE = "2026-10-15"


def load_16k(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(RATE), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768


def speech_mask(x: np.ndarray, k: float = K) -> np.ndarray:
    """True per 20 ms frame that holds speech: energy in the voice band against the file's own floor and speech level."""
    y = sosfilt(butter(4, [300, 3400], "bandpass", fs=RATE, output="sos"), x)
    n = int(RATE * FRAME_S)
    frames = y[: len(y) // n * n].reshape(-1, n)
    db = 20 * np.log10(np.sqrt(np.mean(frames ** 2, axis=1)) + 1e-5)
    smooth = np.convolve(np.pad(db, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    floor, level = np.percentile(smooth, 5), np.percentile(smooth, 90)
    return smooth > floor + k * (level - floor)


def split_on_silence(x: np.ndarray, k: float = K, min_gap: float = MIN_GAP_S) -> list[tuple[float, float]]:
    """(start, end) seconds of the utterances. Never longer than MAX_S: a longer one is cut at its quietest second half."""
    mask = speech_mask(x, k)
    edges = np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(np.int8), [0]])))
    runs = [[a * FRAME_S, b * FRAME_S] for a, b in zip(edges[::2], edges[1::2])]
    merged: list[list[float]] = []
    for a, b in runs:
        if merged and a - merged[-1][1] < min_gap:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    total = len(x) / RATE
    out: list[tuple[float, float]] = []
    for a, b in merged:
        if b - a < MIN_SPEECH_S:
            continue
        a, b = max(0.0, a - PAD_S), min(total, b + PAD_S)
        while b - a > MAX_S:
            n = int(RATE * FRAME_S)
            lo, hi = int((a + MAX_S * 0.5) * RATE), int((a + MAX_S) * RATE)
            seg = x[lo: hi][: (hi - lo) // n * n].reshape(-1, n)
            at = lo / RATE + int(np.argmin(np.sum(seg ** 2, axis=1))) * FRAME_S
            out.append((a, at))
            a = at
        out.append((a, b))
    return out or [(0.0, total)]


def piece(x: np.ndarray, start: float, end: float) -> bytes:
    pcm = (np.clip(x[int(start * RATE): int(end * RATE)], -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm)
    return buf.getvalue()


def asr_config():
    """ASR_* from the environment, completed by .env.voice (what setup_voice.sh wrote); .env's ASR_* are not read."""
    from dotenv import dotenv_values

    from core.asr.config import ASRConfig

    file = {k: v for k, v in dotenv_values(ROOT / ".env.voice").items() if k.startswith("ASR_") and v}
    env = {k: v for k, v in os.environ.items() if k.startswith("ASR_") and v}
    return ASRConfig.from_env({"ASR_PROMPT_ENABLED": "true", **file, **env})


def transcribe(service, config, x: np.ndarray) -> list[dict]:
    """[{start, end, text, asr_sec}] one per utterance, raw ASR text."""
    from core.voice.asr import token_cap

    out = []
    for start, end in split_on_silence(x):
        service.transcriber.config = replace(config, max_new_tokens=token_cap(end - start))
        t0 = time.perf_counter()
        res = service.transcribe(piece(x, start, end))
        if res.status != "success":
            raise RuntimeError(f"{start:.1f}-{end:.1f}s: {res.error}")
        out.append({"start": round(start, 2), "end": round(end, 2), "text": (res.raw_text or "").strip(),
                    "asr_sec": round(time.perf_counter() - t0, 2)})
    return out


def hypothesis(utterances: list[dict], call_date: str, skus: dict[str, str], mode: str = "llm") -> dict:
    """mode "llm": eval.runners.asr_entities (rules + one LLM call); "rules": core.speech.entities only."""
    from core.agent.normalize import normalize_text
    from core.speech import normalize
    from core.speech.entities import extract_entities
    from core.voice.asr import clean

    kept = [c for c in (clean(u["text"]) for u in utterances) if c]
    text = " ".join(kept)
    if mode == "llm":
        from eval.runners.asr_entities import entities as llm_entities

        return {"text": normalize(text, "bac").text, "entities": llm_entities(text, call_date, skus)}
    written = " ".join(normalize_text(c, "whisper_turbo") for c in kept)
    entities = extract_entities(written, call_date, skus)
    return {"text": normalize(text, "bac").text,
            "entities": {k: (v[0] if isinstance(v, list) else v) for k, v in entities.items()}}


def main() -> None:
    from core.asr.service import ASRService
    from simulator.audio.ground_truth import sku_by_term

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--asr-dir", type=Path, required=True, help="folder that gets hypotheses.json (and may hold ground_truth.json)")
    ap.add_argument("--audio", type=Path, help="folder with the recordings (default: <asr-dir>/audio)")
    ap.add_argument("--date", default="", help="call date for relative days (default: ground_truth reference_date, else BTC's 2026-10-15)")
    ap.add_argument("--details", type=Path, help="also write utterances (start, end, raw text, seconds) to this JSON")
    ap.add_argument("--entities", choices=["llm", "rules"], default="llm",
                    help="llm: rules + one LLM call per dialogue (needs OPENAI_API_KEY); rules: offline, fewer keys")
    a = ap.parse_args()
    audio = a.audio or a.asr_dir / "audio"
    gt_path = a.asr_dir / "ground_truth.json"
    gt = json.loads(gt_path.read_text(encoding="utf-8")) if gt_path.exists() else {}
    wanted = [d["id"] for d in gt.get("dialogues", [])]
    files = {p.stem: p for p in sorted(audio.iterdir()) if p.suffix.lower() in EXTENSIONS}
    if missing := [i for i in wanted if i not in files]:
        print(f"no audio for: {', '.join(missing)}")
    ids = [i for i in wanted if i in files] if wanted else sorted(files)
    if not ids:
        raise SystemExit(f"no recordings in {audio}")
    config = asr_config()
    print(f"ASR {config.backend} {Path(config.model_name).name} on {config.device}, prompt {config.prompt_enabled}", flush=True)
    service, skus = ASRService(config=config), sku_by_term()
    call_date = a.date or gt.get("reference_date") or REFERENCE_DATE
    hyps, details = {}, {}
    for i in ids:
        x = load_16k(files[i])
        details[i] = transcribe(service, config, x)
        hyps[i] = hypothesis(details[i], call_date, skus, a.entities)
        print(f"{i}: {len(details[i])} utterances, {len(x) / RATE:.1f}s audio, "
              f"{sum(u['asr_sec'] for u in details[i]):.1f}s ASR, entities {len(hyps[i]['entities'])}", flush=True)
    (a.asr_dir / "hypotheses.json").write_text(json.dumps(hyps, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.details:
        a.details.write_text(json.dumps(details, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"→ {a.asr_dir / 'hypotheses.json'}")


if __name__ == "__main__":
    main()
