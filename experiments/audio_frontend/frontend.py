"""Audio front-end bench: noisy customer streams from the team's domain audio, denoisers and VADs.

Runs in its own venv (experiments/audio_frontend/.venv, Python 3.11: DeepFilterNet needs torch 2.2). See README.md.
"""

from __future__ import annotations

import ctypes
import json
import wave
import zlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

ROOT = Path(__file__).resolve().parents[2]
ASR_DIR = ROOT / "data" / "asr_team"
NOISE_DIR = ROOT / "data" / "noise" / "demand"
OUT = ROOT / "data" / "noise" / "bench"  # git-ignored
SR = 16000

DEMAND = {"cafe": "PCAFETER", "nha_hang": "PRESTO", "duong_pho": "STRAFFIC", "phong_khach": "DLIVING",
          "van_phong": "OOFFICE", "xe_buyt": "TBUS"}
SYNTH = ("nguoi_noi", "tivi")  # babble of 4 other voices; one voice + music (TV)
NOISES = (*DEMAND, *SYNTH)
SNRS = (0, 5, 10, 15, 20)
LEAD_S = 2.0  # noise only before the first turn (the room before the customer speaks)
GAP_S = (1.5, 4.0)  # pause between customer turns


# ---------------------------------------------------------------- io
def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
        rate, ch = w.getframerate(), w.getnchannels()
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return to_rate(x, rate, SR)


def write_wav(path: Path, x: np.ndarray, rate: int = SR) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def to_rate(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst:
        return x.astype(np.float32)
    g = np.gcd(src, dst)
    return resample_poly(x, dst // g, src // g).astype(np.float32)


def manifest() -> dict[str, dict]:
    return {m["session_id"]: m for m in map(json.loads, (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}


def pick_sessions(n: int) -> list[str]:
    """`n` sessions with audio and ≥ 2 customer turns, the same share of each region, deterministic."""
    m = manifest()
    ok = [s for s, r in m.items() if (ASR_DIR / r["wav"]).exists() and sum(t["speaker"] == "C" for t in r["turns"]) >= 2]
    regions = sorted({m[s]["region"] for s in ok})
    by = {g: sorted((s for s in ok if m[s]["region"] == g), key=lambda s: zlib.crc32(s.encode())) for g in regions}
    out: list[str] = []
    while len(out) < n:
        for g in regions:
            if by[g] and len(out) < n:
                out.append(by[g].pop(0))
    return sorted(out)


# ---------------------------------------------------------------- streams
@dataclass
class Stream:
    sid: str
    clean: np.ndarray  # customer speech only, 16 kHz
    turns: list[dict]  # {"idx", "turn_id", "start", "end"} in stream seconds
    speech: np.ndarray  # bool per 10 ms frame: oracle speech on the clean signal


def speech_level(x: np.ndarray, frame: int = 320) -> float:
    """RMS of the louder half of the 20 ms frames (pauses do not lower it)."""
    f = np.sqrt(np.mean(x[: len(x) // frame * frame].reshape(-1, frame) ** 2, axis=1))
    return float(np.sqrt(np.mean(np.sort(f)[len(f) // 2:] ** 2)))


def oracle_speech(x: np.ndarray, level: float) -> np.ndarray:
    """10 ms frames above level - 35 dB, short holes (< 150 ms) filled: speech as the clean signal has it."""
    n = SR // 100
    f = np.sqrt(np.mean(x[: len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    on = f > level * 10 ** (-35 / 20)
    idx = np.flatnonzero(on)
    for a, b in zip(idx[:-1], idx[1:]):
        if 1 < b - a <= 15:
            on[a:b] = True
    return on


def build_stream(sid: str) -> Stream:
    rec = manifest()[sid]
    full = read_wav(ASR_DIR / rec["wav"])
    rng = np.random.default_rng(zlib.crc32(sid.encode()))
    parts, turns, at = [np.zeros(int(LEAD_S * SR), np.float32)], [], LEAD_S
    for i, t in enumerate(rec["turns"], 1):
        if t["speaker"] != "C":
            continue
        seg = full[int(t["start"] * SR): int(t["end"] * SR)]
        if turns:
            gap = np.zeros(int(rng.uniform(*GAP_S) * SR), np.float32)
            parts.append(gap)
            at += len(gap) / SR
        turns.append({"idx": i, "turn_id": t["turn_id"], "start": round(at, 3), "end": round(at + len(seg) / SR, 3)})
        parts.append(seg)
        at += len(seg) / SR
    parts.append(np.zeros(int(1.5 * SR), np.float32))
    clean = np.concatenate(parts)
    return Stream(sid, clean, turns, oracle_speech(clean, speech_level(clean)))


@lru_cache(maxsize=8)
def _demand(env: str) -> np.ndarray:
    return read_wav(NOISE_DIR / env / "ch01.wav")


@lru_cache(maxsize=1)
def _voices() -> list[np.ndarray]:
    """Agent turns of sessions outside the bench: other people talking (babble / TV)."""
    m, used = manifest(), set(pick_sessions(40))
    out = []
    for sid in sorted(m, key=lambda s: zlib.crc32(s.encode()))[::-1]:
        if sid in used or not (ASR_DIR / m[sid]["wav"]).exists():
            continue
        x = read_wav(ASR_DIR / m[sid]["wav"])
        out.append(np.concatenate([x[int(t["start"] * SR): int(t["end"] * SR)] for t in m[sid]["turns"] if t["speaker"] == "A"]))
        if len(out) == 8:
            break
    return out


def _loop(x: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    start = int(rng.integers(0, len(x)))
    return np.resize(np.roll(x, -start), n)


def _unit(x: np.ndarray) -> np.ndarray:
    return x / (np.sqrt(np.mean(x ** 2)) + 1e-9)


def _music(n: int, rng: np.random.Generator) -> np.ndarray:
    """Background music: chords of harmonic tones changing every ~0.5 s, plus a beat."""
    t = np.arange(n) / SR
    out = np.zeros(n, np.float32)
    step = int(0.5 * SR)
    for a in range(0, n, step):
        base = 110 * 2 ** (rng.integers(0, 12) / 12)
        seg = t[a: a + step]
        for ratio in (1, 1.26, 1.5, 2):
            for h in (1, 2, 3):
                out[a: a + step] += np.sin(2 * np.pi * base * ratio * h * seg) / h
    beat = (np.sin(2 * np.pi * 2 * t) > 0.95).astype(np.float32) * sosfilt(butter(2, 150, fs=SR, output="sos"), rng.standard_normal(n))
    return _unit(out) + 0.6 * _unit(beat)


def noise(kind: str, n: int, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    if kind in DEMAND:
        return _unit(_loop(_demand(DEMAND[kind]), n, rng))
    voices = _voices()
    if kind == "nguoi_noi":
        picks = rng.choice(len(voices), 4, replace=False)
        return _unit(sum(_unit(_loop(voices[i], n, rng)) for i in picks))
    if kind == "tivi":
        return _unit(_unit(_loop(voices[int(rng.integers(len(voices)))], n, rng)) + 0.5 * _music(n, rng))
    raise ValueError(kind)


def mix(s: Stream, kind: str, snr_db: float) -> np.ndarray:
    if kind == "sach":
        return s.clean.copy()
    on = s.speech.repeat(SR // 100)
    level = speech_level(s.clean[: len(on)][on]) if s.speech.any() else 0.1
    return (s.clean + noise(kind, len(s.clean), zlib.crc32(f"{s.sid}|{kind}".encode())) * level * 10 ** (-snr_db / 20)).astype(np.float32)


# ---------------------------------------------------------------- denoisers (all: 16 kHz float in, 16 kHz float out)
def fe_none(x: np.ndarray) -> np.ndarray:
    return x


def fe_webrtc(x: np.ndarray) -> np.ndarray:
    """WebRTC APM noise suppression + AGC: close to the browser's getUserMedia(noiseSuppression, autoGainControl)."""
    from webrtc_noise_gain import AudioProcessor

    ap = AudioProcessor(3, 2)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2")
    n = len(pcm) // 160 * 160
    out = b"".join(ap.Process10ms(pcm[i: i + 160].tobytes()).audio for i in range(0, n, 160))
    return np.concatenate([np.frombuffer(out, "<i2").astype(np.float32) / 32768, np.zeros(len(x) - n, np.float32)])


def fe_rnnoise(x: np.ndarray) -> np.ndarray:
    """RNNoise (Xiph), 10 ms frames at 48 kHz."""
    from pyrnnoise.rnnoise import lib

    st = lib.rnnoise_create(None)
    y = to_rate(x, SR, 48000) * 32768
    n = len(y) // 480 * 480
    out = np.zeros(len(y), np.float32)
    buf = (ctypes.c_float * 480)()
    ptr = ctypes.cast(buf, ctypes.POINTER(ctypes.c_float))
    for i in range(0, n, 480):
        ctypes.memmove(buf, np.ascontiguousarray(y[i: i + 480], np.float32).ctypes.data, 480 * 4)
        lib.rnnoise_process_frame(st, ptr, ptr)
        out[i: i + 480] = np.frombuffer(buf, np.float32)
    lib.rnnoise_destroy(st)
    return to_rate(out / 32768, 48000, SR)[: len(x)]


@lru_cache(maxsize=1)
def _df():
    from df.enhance import init_df

    return init_df(log_level="ERROR")


def fe_dfn3(x: np.ndarray) -> np.ndarray:
    """DeepFilterNet3 at 48 kHz (whole stream at once)."""
    import torch
    from df.enhance import enhance

    model, state, _ = _df()
    y = enhance(model, state, torch.from_numpy(to_rate(x, SR, 48000)).unsqueeze(0)).squeeze(0).numpy()
    return to_rate(y, 48000, SR)[: len(x)]


FRONTENDS = {"none": fe_none, "webrtc": fe_webrtc, "rnnoise": fe_rnnoise, "dfn3": fe_dfn3}


# ---------------------------------------------------------------- VADs
@dataclass
class Params:
    """The browser's turn rules (ui/lib/voice/mic.ts): preroll, start run, silence that ends, min / max length."""

    preroll_ms: int = 300
    silence_ms: int = 700
    min_speech_ms: int = 250
    max_speech_ms: int = 30000


def _segment(voiced: np.ndarray, frame_ms: int, start_frames: int, p: Params) -> list[tuple[float, float, bool]]:
    """mic.ts state machine over per-frame decisions → [(start_s, end_s, hit_max)]; end = last voiced frame + silence."""
    out, speaking, run, silent, speech, begin = [], False, 0, 0, 0, 0
    pre = p.preroll_ms // frame_ms
    for i, v in enumerate(voiced):
        if not speaking:
            run = run + 1 if v else 0
            if run >= start_frames:
                speaking, begin, speech, silent = True, max(0, i - run + 1 - pre), run * frame_ms, 0
            continue
        speech += frame_ms
        silent = 0 if v else silent + frame_ms
        if silent >= p.silence_ms or speech >= p.max_speech_ms:
            if speech - silent >= p.min_speech_ms:
                out.append((begin * frame_ms / 1000, (i + 1) * frame_ms / 1000, speech >= p.max_speech_ms))
            speaking, run = False, 0
    if speaking and speech - silent >= p.min_speech_ms:
        out.append((begin * frame_ms / 1000, len(voiced) * frame_ms / 1000, False))
    return out


def vad_energy(x: np.ndarray, p: Params = Params()) -> list[tuple[float, float, bool]]:
    """Port of ui/lib/voice/mic.ts: 20 ms RMS over an adaptive noise floor, 3 voiced frames to start."""
    n = SR // 50
    rms = np.sqrt(np.mean(x[: len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    voiced, floor, speaking, run, silent, speech = [], 0.005, False, 0, 0, 0
    for r in rms:  # the floor only moves outside speech, so the state machine is replayed here
        v = r > max(floor * 3.5, 0.012)
        if not speaking and not v:
            floor = floor * 0.97 + r * 0.03
        voiced.append(v)
        if not speaking:
            run = run + 1 if v else 0
            if run >= 3:
                speaking, speech, silent = True, run * 20, 0
        else:
            speech += 20
            silent = 0 if v else silent + 20
            if silent >= p.silence_ms or speech >= p.max_speech_ms:
                speaking, run = False, 0
    return _segment(np.array(voiced), 20, 3, p)


@lru_cache(maxsize=1)
def _silero():
    from silero_vad import load_silero_vad

    return load_silero_vad(onnx=True)


def silero_probs(x: np.ndarray) -> np.ndarray:
    model = _silero()
    model.reset_states()
    import torch

    n = len(x) // 512 * 512
    t = torch.from_numpy(np.ascontiguousarray(x[:n], np.float32))
    return np.array([float(model(t[i: i + 512], SR)) for i in range(0, n, 512)])


def vad_silero(x: np.ndarray, p: Params = Params(), thr: float = 0.5) -> list[tuple[float, float, bool]]:
    """Silero VAD v5, 32 ms frames: start above `thr` for 2 frames, stay in speech above thr - 0.15."""
    probs = silero_probs(x)
    voiced, speaking, run, silent, speech = [], False, 0, 0, 0
    for pr in probs:
        v = pr >= (thr - 0.15 if speaking else thr)
        voiced.append(v)
        if not speaking:
            run = run + 1 if v else 0
            if run >= 2:
                speaking, speech, silent = True, run * 32, 0
        else:
            speech += 32
            silent = 0 if v else silent + 32
            if silent >= p.silence_ms or speech >= p.max_speech_ms:
                speaking, run = False, 0
    return _segment(np.array(voiced), 32, 2, p)


def vad_silero_gate(x: np.ndarray, p: Params = Params(), thr: float = 0.5, below_db: float = 15) -> list[tuple[float, float, bool]]:
    """Silero + level gate: a frame counts only if it is also within `below_db` of the customer's own speech level,
    learned online from confident frames (the near-field caller is louder than people behind them)."""
    probs = silero_probs(x)
    rms = np.sqrt(np.mean(x[: len(probs) * 512].reshape(-1, 512) ** 2, axis=1))
    level, voiced, speaking, run, silent, speech = None, [], False, 0, 0, 0
    for pr, r in zip(probs, rms):
        if pr >= 0.8 and r > 1e-4:
            level = r if level is None else max(level * 0.995, 0.9 * level + 0.1 * r) if r > level * 0.5 else level
        gate = level is None or r >= level * 10 ** (-below_db / 20)
        v = gate and pr >= (thr - 0.15 if speaking else thr)
        voiced.append(v)
        if not speaking:
            run = run + 1 if v else 0
            if run >= 2:
                speaking, speech, silent = True, run * 32, 0
        else:
            speech += 32
            silent = 0 if v else silent + 32
            if silent >= p.silence_ms or speech >= p.max_speech_ms:
                speaking, run = False, 0
    return _segment(np.array(voiced), 32, 2, p)


VADS = {"energy": vad_energy, "silero": vad_silero, "silero_gate": vad_silero_gate}


# ---------------------------------------------------------------- VAD scoring
def score_vad(s: Stream, segs: list[tuple[float, float, bool]]) -> dict:
    """Turn-level: each customer turn should come out as exactly one utterance that starts before it and ends soon after."""
    sp = s.speech
    mask = np.zeros(len(sp), bool)
    for a, b, _ in segs:
        mask[int(a * 100): int(b * 100)] = True
    tp, fp, fn = int((mask & sp).sum()), int((mask & ~sp).sum()), int((~mask & sp).sum())
    ref = [(t["start"], t["end"]) for t in s.turns]
    false_trig = sum(1 for a, b, _ in segs if sp[int(a * 100): int(b * 100)].mean() < 0.2) if segs else 0
    good = missed = split = merged = clipped = 0
    lat = []
    for ra, rb in ref:
        hits = [(a, b, m) for a, b, m in segs if a < rb and b > ra]
        if not hits:
            missed += 1
            continue
        if len(hits) > 1:
            split += 1
        a, b, m = hits[0][0], hits[-1][1], any(h[2] for h in hits)
        spans_other = any(a < xb and b > xa for xa, xb in ref if (xa, xb) != (ra, rb))
        merged += spans_other or m
        clip = a > ra + 0.1
        clipped += clip
        end_lat = b - rb
        lat.append(end_lat)
        good += len(hits) == 1 and not spans_other and not m and not clip and -0.2 <= end_lat <= 1.5
    return {"turns": len(ref), "good": good, "missed": missed, "split": split, "merged": merged, "clipped": clipped,
            "false_trig": false_trig, "utts": len(segs), "end_lat": lat, "tp": tp, "fp": fp, "fn": fn}
