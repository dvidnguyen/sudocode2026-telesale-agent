import json
import wave
from pathlib import Path

import numpy as np
import pytest

from core.voice.frontend import ROOT, FrontendConfig, Resampler, StreamFrontend, SpeechStart, Utterance

MODELS = (Path(FrontendConfig().dfn3_model), Path(FrontendConfig().vad_model))
needs_models = pytest.mark.skipif(not all(p.exists() for p in MODELS), reason="front-end ONNX models not downloaded")
ASR_DIR = ROOT / "data" / "asr_team"


def test_config_from_env():
    c = FrontendConfig.from_env({"VOICE_DENOISE": "none", "VOICE_VAD_GATE_DB": "20", "VOICE_ASR_AUDIO": "denoised"})
    assert (c.denoise, c.gate_db, c.asr_audio, c.vad) == ("none", 20.0, "denoised", "silero_gate")


@pytest.mark.parametrize("src,dst", [(16000, 48000), (8000, 16000), (48000, 16000)])
def test_resampler_streaming_keeps_a_tone(src, dst):
    t = np.arange(src) / src
    x = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    r = Resampler(src, dst)
    y = np.concatenate([r(x[i: i + src // 50]) for i in range(0, src, src // 50)])
    assert abs(len(y) - dst) <= 1
    d = int(round(r.delay))
    ref = np.sin(2 * np.pi * 440 * np.arange(dst) / dst)
    mid = slice(dst // 4, dst * 3 // 4)
    assert np.abs(y[d:][mid] - ref[: len(y) - d][mid]).max() < 0.02


def _customer_stream(rate: int = 16000) -> tuple[np.ndarray, int]:
    """Customer turns of one team session with 2 s pauses between them, plus room-like noise."""
    rec = next(m for m in map(json.loads, (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines())
               if (ASR_DIR / m["wav"]).exists() and sum(t["speaker"] == "C" for t in m["turns"]) >= 3)
    with wave.open(str(ASR_DIR / rec["wav"])) as w:
        sr = w.getframerate()
        full = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    from scipy.signal import resample_poly

    full = resample_poly(full, rate, sr).astype(np.float32)
    gap = np.zeros(2 * rate, np.float32)
    turns = [full[int(t["start"] * rate): int(t["end"] * rate)] for t in rec["turns"] if t["speaker"] == "C"]
    x = np.concatenate([gap] + [p for seg in turns for p in (seg, gap)])
    rng = np.random.default_rng(0)
    return x + 0.01 * rng.standard_normal(len(x)).astype(np.float32), len(turns)


@needs_models
@pytest.mark.skipif(not (ASR_DIR / "manifest.jsonl").exists(), reason="team audio not present")
@pytest.mark.parametrize("denoise", ["dfn3", "none"])
def test_one_utterance_per_customer_turn(denoise):
    x, n_turns = _customer_stream()
    if not len(x) or n_turns < 3:
        pytest.skip("no session audio")
    fe = StreamFrontend(FrontendConfig(denoise=denoise), sample_rate=16000)
    events = []
    for i in range(0, len(x), 320):  # 20 ms chunks, as a call would deliver them
        events += fe.push(x[i: i + 320])
    events += fe.flush()
    utts = [e for e in events if isinstance(e, Utterance)]
    assert sum(isinstance(e, SpeechStart) for e in events) >= len(utts)
    assert len(utts) == n_turns
    u = utts[0]
    assert len(u.raw) == len(u.denoised) and u.voiced_ms >= 250 and not u.hit_max
    assert u.wav()[:4] == b"RIFF"


@needs_models
def test_noise_alone_gives_no_utterance():
    rng = np.random.default_rng(1)
    x = (0.02 * rng.standard_normal(16000 * 5)).astype(np.float32)
    fe = StreamFrontend(FrontendConfig(), sample_rate=16000)
    pcm = (x * 32767).astype("<i2").tobytes()
    events = [e for i in range(0, len(pcm), 640) for e in fe.push(pcm[i: i + 640])] + fe.flush()
    assert not [e for e in events if isinstance(e, Utterance)]


def test_unknown_setting_is_rejected():
    with pytest.raises(ValueError):
        StreamFrontend(FrontendConfig(denoise="rnnoise"))
