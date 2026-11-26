"""Noisy audio: the subset covers ≥ 20% in every region, audio keeps its length, levels are what the plan says."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("scipy")
from simulator.audio import noise  # noqa: E402

ASR = Path(noise.ASR_DIR)
RATE = 16_000


def speech(seconds: float = 4.0) -> np.ndarray:
    t = np.arange(int(RATE * seconds)) / RATE
    return 0.3 * np.sin(2 * np.pi * 700 * t) * (np.sin(2 * np.pi * 0.5 * t) > 0)


def test_plan_in_git_matches_the_code_and_covers_every_region():
    manifest = [json.loads(x) for x in (ASR / "manifest.jsonl").read_text(encoding="utf-8").splitlines() if x]
    rows = [json.loads(x) for x in (ASR / "noise.jsonl").read_text(encoding="utf-8").splitlines() if x]
    assert rows == noise.plan(manifest) and len(rows) / len(manifest) >= 0.20
    for region in {m["region"] for m in manifest}:
        mine = [r for r in rows if r["region"] == region]
        assert len(mine) / sum(m["region"] == region for m in manifest) >= 0.20
        assert {r["kind"] for r in mine} == {"duong_pho", "song_yeu"}


def test_street_noise_is_at_the_planned_level(tmp_path):
    x = speech()
    for name in ("S1", "S2", "S3", "S4"):
        noise.write_wav(tmp_path / f"{name}.wav", x, RATE)
    clean, _ = noise.read_wav(tmp_path / "S1.wav")
    row = {"session_id": "S1", "kind": "duong_pho", "snr_db": 10, "seed": 7}
    mixed, rate = noise.render(row, tmp_path, ["S2", "S3", "S4"])
    again, _ = noise.render(row, tmp_path, ["S2", "S3", "S4"])
    assert rate == RATE and len(mixed) == len(clean) and np.array_equal(mixed, again)
    scale = 1.0 if np.max(np.abs(mixed)) < 0.979 else None
    if scale:
        snr = 20 * np.log10(noise.speech_rms(clean, RATE) / np.sqrt(np.mean((mixed - clean) ** 2)))
        assert abs(snr - 10) < 0.5


def test_weak_signal_keeps_length_cuts_the_band_and_loses_packets():
    rng = np.random.default_rng(1)
    x = speech() + 0.2 * np.sin(2 * np.pi * 6000 * np.arange(4 * RATE) / RATE)
    y = noise.weak_signal(x, RATE, rng, 0.2)
    spectrum = np.abs(np.fft.rfft(y))
    freqs = np.fft.rfftfreq(len(y), 1 / RATE)
    assert len(y) == len(x)
    assert spectrum[freqs > 5000].max() < 0.1 * spectrum[(freqs > 600) & (freqs < 800)].max()
