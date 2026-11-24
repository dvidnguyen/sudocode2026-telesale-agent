"""Noisy versions of the team's ASR audio (đề C.1 M2: ≥ 20% of the audio with street noise or a weak signal).

    PYTHONPATH=. python -m simulator.audio.noise

Reads data/asr_team/manifest.jsonl + audio/<id>.wav, writes:
- data/asr_team/noise.jsonl: which sessions, which noise, at what level (in git; same seed → same audio)
- data/asr_team/audio_noisy/<id>.wav: the noisy audio (not in git; the clean file is never touched)
Length and timing do not change, so ground_truth.json and the segments of the session stay valid.

Noise kinds, all synthetic (no recordings of people):
- `duong_pho` (street): traffic rumble, passing vehicles, horns, plus a faint babble made of other TTS sessions, at
  `snr_db` against the speech level.
- `song_yeu` (weak signal): 300-3400 Hz phone band, 8-bit mu-law, level fading and lost packets (`loss` of 20 ms frames).
"""

from __future__ import annotations

import argparse
import json
import wave
import zlib
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

ASR_DIR = Path(__file__).resolve().parents[2] / "data" / "asr_team"
SHARE = 0.22  # of the sessions with audio
SNR_DB = (5, 10, 15)
LOSS = (0.02, 0.05, 0.08)
BABBLE_VOICES = 3
FRAME_S = 0.02


def plan(manifest: list[dict], share: float = SHARE) -> list[dict]:
    """The noisy subset: the same share of every region, the two kinds in turn, levels cycling. Deterministic."""
    out: list[dict] = []
    for region in sorted({m["region"] for m in manifest}):
        ids = sorted((m["session_id"] for m in manifest if m["region"] == region), key=lambda s: zlib.crc32(s.encode()))
        for i, sid in enumerate(sorted(ids[:-(-len(ids) * int(share * 100) // 100)])):
            row = {"session_id": sid, "region": region, "kind": ("duong_pho", "song_yeu")[i % 2]}
            level = i // 2 % 3
            row.update({"snr_db": SNR_DB[level]} if row["kind"] == "duong_pho" else {"loss": LOSS[level]})
            out.append({**row, "seed": zlib.crc32(sid.encode()), "wav": f"audio_noisy/{sid}.wav"})
    return sorted(out, key=lambda r: r["session_id"])


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path)) as w:
        if (w.getnchannels(), w.getsampwidth()) != (1, 2):
            raise ValueError(f"{path}: expected mono PCM16")
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768, w.getframerate()


def write_wav(path: Path, x: np.ndarray, rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def speech_rms(x: np.ndarray, rate: int) -> float:
    """RMS of the louder half of the 20 ms frames, so pauses do not lower the speech level."""
    n = int(rate * FRAME_S)
    frames = np.sqrt(np.mean(x[: len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    return float(np.sqrt(np.mean(np.sort(frames)[len(frames) // 2:] ** 2)))


def _unit(x: np.ndarray) -> np.ndarray:
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-12)


def _band(x: np.ndarray, low: float, high: float, rate: int) -> np.ndarray:
    return sosfilt(butter(4, [low, high], "bandpass", fs=rate, output="sos"), x)


def street(n: int, rate: int, rng: np.random.Generator, babble: list[np.ndarray]) -> np.ndarray:
    """Street noise of `n` samples, unit RMS."""
    t = np.arange(n) / rate
    out = _unit(_band(rng.standard_normal(n), 40, 400, rate)) + 0.35 * _unit(_band(rng.standard_normal(n), 400, 3000, rate))
    for _ in range(max(1, int(n / rate / 6))):  # a vehicle about every 6 s: a swell of engine noise
        at, width = rng.uniform(0, n / rate), rng.uniform(0.8, 2.0)
        out += rng.uniform(0.5, 1.5) * np.exp(-((t - at) / width) ** 2) * _unit(_band(rng.standard_normal(n), 80, 1200, rate))
    for _ in range(max(1, int(n / rate / 15))):  # a horn about every 15 s
        at, length, f = rng.uniform(0, max(0.1, n / rate - 1)), rng.uniform(0.2, 0.6), rng.uniform(380, 520)
        on = (t >= at) & (t < at + length)
        out[on] += 1.2 * (np.sin(2 * np.pi * f * t[on]) + 0.6 * np.sin(2 * np.pi * 1.26 * f * t[on]))
    for voice in babble:
        out += 0.4 * _unit(np.resize(np.roll(voice, int(rng.integers(len(voice)))), n))
    return _unit(out)


def weak_signal(x: np.ndarray, rate: int, rng: np.random.Generator, loss: float) -> np.ndarray:
    """Phone band, mu-law steps, slow fading and lost 20 ms packets (in bursts of 1-4)."""
    x = _band(x, 300, 3400, rate)
    peak = np.max(np.abs(x)) + 1e-12
    y = np.sign(x) * np.log1p(255 * np.abs(x) / peak) / np.log(256)
    y = np.round(y * 127) / 127
    x = np.sign(y) * peak * (np.power(256, np.abs(y)) - 1) / 255
    n = int(rate * FRAME_S)
    frames = len(x) // n + 1
    fade = np.interp(np.arange(len(x)), np.arange(0, frames + 50, 50) * n, rng.uniform(0.35, 1.0, len(np.arange(0, frames + 50, 50))))
    x = x * fade
    for start in np.flatnonzero(rng.random(frames) < loss / 2.5):
        x[start * n: (start + int(rng.integers(1, 5))) * n] = 0
    return x + 0.01 * speech_rms(x, rate) * rng.standard_normal(len(x))


def render(row: dict, audio_dir: Path, others: list[str]) -> tuple[np.ndarray, int]:
    x, rate = read_wav(audio_dir / f"{row['session_id']}.wav")
    rng = np.random.default_rng(row["seed"])
    if row["kind"] == "song_yeu":
        return weak_signal(x, rate, rng, row["loss"]), rate
    babble = [read_wav(audio_dir / f"{s}.wav")[0] for s in rng.choice(others, BABBLE_VOICES, replace=False)]
    noise = street(len(x), rate, rng, babble) * speech_rms(x, rate) / 10 ** (row["snr_db"] / 20)
    mixed = x + noise
    return mixed / max(1.0, np.max(np.abs(mixed)) / 0.98), rate


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=ASR_DIR)
    ap.add_argument("--plan-only", action="store_true", help="write noise.jsonl without rendering audio")
    a = ap.parse_args()
    manifest = [json.loads(line) for line in (a.root / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if line]
    rows = plan(manifest)
    (a.root / "noise.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    ids = [m["session_id"] for m in manifest]
    for row in [] if a.plan_only else rows:
        x, rate = render(row, a.root / "audio", [s for s in ids if s != row["session_id"]])
        write_wav(a.root / row["wav"], x, rate)
    kinds = {k: sum(r["kind"] == k for r in rows) for k in ("duong_pho", "song_yeu")}
    print(f"{len(rows)}/{len(manifest)} sessions noisy ({100 * len(rows) / len(manifest):.1f}%): {kinds}")


if __name__ == "__main__":
    main()
