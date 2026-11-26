"""BTC D01–D04 ASR set (data/asr_btc): reference text = what is spoken (BTC recording script)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from simulator.audio.btc_set import BTC_GT, build

SRC = Path(__file__).resolve().parents[2].parent / "D01-04"


@pytest.mark.skipif(not (SRC / "D02.json").exists(), reason="D01-04 audio folder not on this machine")
def test_reference_follows_the_recording_script(tmp_path):
    report = build(SRC, tmp_path)
    assert report["dialogues"] == 4 and report["turns_changed_vs_btc"]["D01"] == 0
    built = {d["id"]: d for d in json.loads((tmp_path / "ground_truth.json").read_text())["dialogues"]}
    btc = {d["id"]: d for d in json.loads(BTC_GT.read_text())["dialogues"]}
    spoken = json.loads((SRC / "D02.json").read_text())["turns"]
    assert [t["text"] for t in built["D02"]["turns"]] == [t["text"] for t in spoken]
    assert [t["entities"] for t in built["D02"]["turns"]] == [t["entities"] for t in btc["D02"]["turns"]]
    assert built["D01"]["full_text"] == btc["D01"]["full_text"] or report["turns_changed_vs_btc"]["D01"] == 0
    segments = json.loads((tmp_path / "audio" / "D02.segments.json").read_text())["segments"]
    assert [s["speaker"] for s in segments] == [t["speaker"] for t in btc["D02"]["turns"]]
    # BTC marks D02 noisy: the audio carries BTC's noise, the clean reading stays beside it
    assert [d for d in built if built[d]["noisy"]] == [d for d in btc if btc[d]["noisy"]] == ["D02"]
    assert (tmp_path / "audio_clean" / "D02.wav").read_bytes() == (SRC / "D02.wav").read_bytes()
    assert (tmp_path / "audio" / "D02.wav").read_bytes() != (SRC / "D02.wav").read_bytes()
    assert (tmp_path / "audio" / "D01.wav").read_bytes() == (SRC / "D01.wav").read_bytes()
