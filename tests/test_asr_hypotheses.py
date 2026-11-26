"""Recordings → hypotheses.json: splitting on silence and the hypothesis format (no ASR model)."""

from __future__ import annotations

import numpy as np

from eval.runners.asr_hypotheses import MAX_S, RATE, hypothesis, split_on_silence

rng = np.random.default_rng(1)


def voice(seconds: float) -> np.ndarray:
    t = np.arange(int(seconds * RATE)) / RATE
    return 0.3 * np.sin(2 * np.pi * 800 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t))


def quiet(seconds: float, noise: float = 0.0) -> np.ndarray:
    return noise * rng.standard_normal(int(seconds * RATE))


def test_a_pause_splits_and_a_breath_does_not():
    x = np.concatenate([quiet(0.5), voice(2), quiet(1.0), voice(3), quiet(0.3), voice(1), quiet(0.5)]).astype(np.float32)
    got = split_on_silence(x)
    assert len(got) == 2  # the 1 s pause splits, the 0.3 s breath does not
    assert abs(got[0][0] - 0.3) < 0.15 and abs(got[1][1] - 8.0) < 0.15


def test_background_noise_does_not_hide_the_pause():
    x = np.concatenate([quiet(0.5), voice(2), quiet(1.0), voice(3), quiet(0.5)]) + quiet(7, 0.01)
    assert len(split_on_silence(x.astype(np.float32))) == 2


def test_long_speech_is_cut_below_the_cap_and_nothing_is_lost():
    x = np.concatenate([quiet(0.5), voice(70), quiet(0.5)]).astype(np.float32)
    got = split_on_silence(x)
    assert all(b - a <= MAX_S + 0.01 for a, b in got)
    assert all(abs(a - b) < 1e-6 for (_, b), (a, _) in zip(got, got[1:]))  # contiguous


def test_silence_only_is_still_one_piece():
    assert len(split_on_silence(quiet(2).astype(np.float32))) == 1


def test_hypothesis_drops_invented_credits_and_gives_one_value_per_key():
    said = [{"text": "Dạ máy lọc giá 5.200.000đ, giao về số 12."}, {"text": "Hãy subscribe cho kênh Ghiền Mì Gõ Để không bỏ lỡ những video hấp dẫn"},
            {"text": "Còn mẫu kia 4.890.000đ, số của chị là 0917223456."}]
    h = hypothesis(said, "2026-10-15", {})
    assert "subscribe" not in h["text"] and "năm triệu hai trăm nghìn" in h["text"]
    assert h["entities"]["price_vnd"] == 5200000 and h["entities"]["phone"] == "0917223456"
