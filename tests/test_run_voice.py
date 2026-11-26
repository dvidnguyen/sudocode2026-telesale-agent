"""Voice latency runner: cutting utterances and the numbers it reports (no gateway needed)."""

from __future__ import annotations

import io
import json
import wave

from eval.runners import run_voice as V


def write_wav(path, seconds: float, rate: int = 8000) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x01\x00" * int(rate * seconds))


def test_cut_returns_a_wav_of_that_span(tmp_path):
    write_wav(tmp_path / "a.wav", 3.0)
    with wave.open(io.BytesIO(V.cut(tmp_path / "a.wav", 1.0, 2.5))) as w:
        assert w.getnframes() == 12_000 and w.getframerate() == 8000
    with wave.open(io.BytesIO(V.cut(tmp_path / "a.wav", 2.9, 9.0))) as w:
        assert w.getnframes() == 800  # past the end: what is left


def test_utterances_are_the_customer_segments(tmp_path):
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "S1.segments.json").write_text(json.dumps({"segments": [
        {"start": 0, "end": 1, "speaker": "C"}, {"start": 1, "end": 2, "speaker": "A"}, {"start": 2, "end": 3, "speaker": "C"}]}))
    assert V.utterances("S1", tmp_path) == [(0, 1), (2, 3)]


def turn(ttfa, **k) -> dict:
    return {"ttfa_ms": ttfa, "ttfa_content_ms": ttfa, "asr_ms": 100, "warmup": False, "unclear": False, "error": None, **k}


def test_summary_drops_warmup_and_unclear_turns_and_needs_100():
    rows = [turn(9000, warmup=True)] * 3 + [turn(1000)] * 99 + [turn(400, unclear=True)] + [turn(None, error="tts")]
    out = V.summary(rows, 1)
    assert out["with_audio"] == 99 and out["ttfa_ms"]["p95"] == 1000 and not out["pass"] and not out["enough_turns"]
    out = V.summary(rows + [turn(1000)], 2)
    assert out["enough_turns"] and out["pass"] and out["calls_at_once"] == 2 and out["unclear"] == 1 and out["errors"] == 1
    assert not V.summary([turn(2600)] * 110, 1)["pass"]


def test_percentile_is_nearest_rank():
    assert V.percentile([1, 2, 3, 4], 50) == 2 and V.percentile(list(range(1, 101)), 95) == 95 and V.percentile([], 95) is None
