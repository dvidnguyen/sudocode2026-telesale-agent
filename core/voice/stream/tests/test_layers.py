import json
import wave
from pathlib import Path

import numpy as np
import pytest

from core.voice.stream import EndOfTurn, MaybeEnd, SpeechStart, StreamConfig, StreamSession, Utterance
from core.voice.stream.audio_in import Agc, AudioIn, HighPass, Resampler
from core.voice.stream.config import ROOT
from core.voice.stream.endpoint import DualGateEndpointer, SilenceEndpointer, make_endpointer
from core.voice.stream.vad import FRAME_MS, VAD_FRAME, VadFrame

MODELS = (Path(StreamConfig().dfn3_model), Path(StreamConfig().vad_model))
needs_models = pytest.mark.skipif(not all(p.exists() for p in MODELS), reason="voice ONNX models not downloaded")
ASR_DIR = ROOT / "data" / "asr_team"


# ------------------------------------------------------------------ config
def test_config_from_env():
    c = StreamConfig.from_env({"VOICE_DENOISE": "none", "VOICE_VAD_GATE_DB": "20", "VOICE_ASR_AUDIO": "denoised",
                               "VOICE_ENDPOINTER": "dual_gate", "VOICE_VAD_AGC": "true"})
    assert (c.denoise, c.gate_db, c.asr_audio, c.vad, c.endpointer, c.vad_agc) == ("none", 20.0, "denoised", "silero_gate", "dual_gate", True)


def test_unknown_setting_is_rejected():
    with pytest.raises(ValueError):
        StreamConfig(denoise="rnnoise")
    with pytest.raises(ValueError):
        StreamConfig(endpointer="semantic")


# ------------------------------------------------------------------ L0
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


def test_highpass_removes_hum_keeps_voice_band():
    t = np.arange(16000) / 16000
    hp = HighPass()
    hum = np.concatenate([hp(c) for c in np.split((0.5 * np.sin(2 * np.pi * 30 * t)).astype(np.float32), 50)])
    hp = HighPass()
    tone = np.concatenate([hp(c) for c in np.split((0.5 * np.sin(2 * np.pi * 400 * t)).astype(np.float32), 50)])
    assert np.sqrt(np.mean(hum[4000:] ** 2)) < 0.05
    assert np.sqrt(np.mean(tone[4000:] ** 2)) > 0.3


def test_agc_lifts_quiet_speech_and_keeps_length():
    x = (0.01 * np.sin(2 * np.pi * 300 * np.arange(32000) / 16000)).astype(np.float32)
    agc = Agc()
    chunks = [agc(c) for c in np.array_split(x, 37)]  # uneven chunks: the 10 ms remainder is carried
    y = np.concatenate(chunks)
    assert len(x) - len(y) < 160
    assert np.sqrt(np.mean(y[-4000:] ** 2)) > 5 * np.sqrt(np.mean(x ** 2))


def test_audio_in_branches_stay_equal_without_models():
    a = AudioIn(StreamConfig(denoise="none", vad_hpf=True, vad_agc=True))
    n_raw = n_clean = 0
    for _ in range(50):
        raw, clean = a.push(np.random.default_rng(0).standard_normal(333).astype(np.float32) * 0.1)
        assert len(raw) == len(clean)
        n_raw += len(raw)
        n_clean += len(clean)
    assert 50 * 333 - n_raw < 160


# ------------------------------------------------------------------ L2 on synthetic VAD frames
def frames(pattern: str, start: int = 0, quiet_db: float = -20.0) -> list[VadFrame]:
    """'1' voiced and loud, 'q' voiced but `quiet_db` below the caller's level, '0' silence; one char per 32 ms."""
    out = []
    for i, c in enumerate(pattern):
        p, rel = {"1": (0.95, 0.0), "q": (0.9, quiet_db), "0": (0.02, -40.0)}[c]
        out.append(VadFrame(start + i * VAD_FRAME, p, 0.1, rel, rel >= -15))
    return out


def run(ep, fs):
    return [e for f in fs for e in ep.push(f)] + ep.flush()


def test_silence_endpointer_start_maybe_end():
    cfg = StreamConfig()
    ev = run(SilenceEndpointer(cfg), frames("000" + "1" * 20 + "0" * 30))
    kinds = [type(e) for e in ev]
    assert kinds == [SpeechStart, MaybeEnd, EndOfTurn]
    end = ev[-1]
    assert end.last_voiced == (3 + 20) * VAD_FRAME
    assert end.stop - end.last_voiced >= cfg.silence_ms * 16
    assert end.voiced_ms == 20 * FRAME_MS
    assert not end.hit_max


def test_short_burst_is_dropped():
    ev = run(SilenceEndpointer(StreamConfig()), frames("0011100000000000000000000000"))
    assert not [e for e in ev if isinstance(e, EndOfTurn)]


def test_pause_shorter_than_silence_keeps_one_turn():
    ev = run(SilenceEndpointer(StreamConfig()), frames("1" * 15 + "0" * 15 + "1" * 15 + "0" * 30))  # 480 ms pause
    assert len([e for e in ev if isinstance(e, EndOfTurn)]) == 1
    assert len([e for e in ev if isinstance(e, MaybeEnd)]) == 2  # raised again at the second pause


def test_dual_gate_keeps_quiet_sentence_end_in_the_turn():
    pat = "1" * 15 + "q" * 25 + "1" * 10 + "0" * 30  # 800 ms quieter tail (-20 dB) inside a turn
    single = run(SilenceEndpointer(StreamConfig()), frames(pat))
    dual = run(DualGateEndpointer(StreamConfig(endpointer="dual_gate")), frames(pat))
    assert len([e for e in single if isinstance(e, EndOfTurn)]) == 2  # 15 dB gate: the quiet part is silence
    assert len([e for e in dual if isinstance(e, EndOfTurn)]) == 1


def test_dual_gate_does_not_open_a_turn_on_quiet_voices():
    ev = run(make_endpointer(StreamConfig(endpointer="dual_gate")), frames("q" * 40 + "0" * 30))
    assert not ev


def test_max_speech_closes_the_turn():
    cfg = StreamConfig(max_speech_ms=1000)
    ev = run(SilenceEndpointer(cfg), frames("1" * 60))
    ends = [e for e in ev if isinstance(e, EndOfTurn)]
    assert ends[0].hit_max


# ------------------------------------------------------------------ whole session on team audio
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
@pytest.mark.parametrize("denoise,endpointer", [("dfn3", "silence"), ("none", "silence"), ("dfn3", "dual_gate")])
def test_one_utterance_per_customer_turn(denoise, endpointer):
    x, n_turns = _customer_stream()
    if not len(x) or n_turns < 3:
        pytest.skip("no session audio")
    s = StreamSession(StreamConfig(denoise=denoise, endpointer=endpointer), sample_rate=16000)
    events = []
    for i in range(0, len(x), 320):  # 20 ms chunks, as a call would deliver them
        events += s.push(x[i: i + 320])
    events += s.flush()
    utts = [e for e in events if isinstance(e, Utterance)]
    assert sum(isinstance(e, SpeechStart) for e in events) >= len(utts)
    assert len(utts) == n_turns
    u = utts[0]
    assert len(u.raw) == len(u.denoised) and u.voiced_ms >= 250 and not u.hit_max
    assert u.start_s < u.last_voiced_s < u.end_s
    assert u.wav()[:4] == b"RIFF"


@needs_models
def test_noise_alone_gives_no_utterance():
    rng = np.random.default_rng(1)
    x = (0.02 * rng.standard_normal(16000 * 5)).astype(np.float32)
    s = StreamSession(StreamConfig(), sample_rate=16000)
    pcm = (x * 32767).astype("<i2").tobytes()
    events = [e for i in range(0, len(pcm), 640) for e in s.push(pcm[i: i + 640])] + s.flush()
    assert not [e for e in events if isinstance(e, Utterance)]
