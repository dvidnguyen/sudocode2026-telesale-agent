"""Recompute the VAD cuts of the kept streams (data/noise/bench/streams/*/*/*.json) with the chosen silero_gate level.

    .venv/bin/python recut.py --gate 20
"""

from __future__ import annotations

import argparse
import json
import os
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")

import frontend as F  # noqa: E402


def one(args: tuple[str, float]) -> None:
    wav, gate = Path(args[0]), args[1]
    x = F.read_wav(wav)
    meta = json.loads(wav.with_suffix(".json").read_text(encoding="utf-8"))
    meta["cuts"] = {"energy": F.vad_energy(x), "silero": F.vad_silero(x), "silero_gate": F.vad_silero_gate(x, below_db=gate)}
    meta["gate_db"] = gate
    wav.with_suffix(".json").write_text(json.dumps(meta), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", type=float, required=True)
    a = ap.parse_args()
    wavs = sorted(str(p) for p in (F.OUT / "streams").glob("*/*/*.wav"))
    with Pool(8) as p:
        p.map(one, [(w, a.gate) for w in wavs])
    print(f"{len(wavs)} streams recut, gate {a.gate} dB")


if __name__ == "__main__":
    main()
