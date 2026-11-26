"""VAD × denoiser on noisy customer streams.

    .venv/bin/python bench_vad.py --pilot          # 4 sessions, 0/10 dB, to check the setup
    .venv/bin/python bench_vad.py                  # 40 sessions × (clean + 8 noises × 3 SNR) × 4 front-ends × 2 VADs

Writes data/noise/bench/vad_rows.jsonl (one row per session × condition × front-end × VAD), timing.json, and for the
ASR subset the processed streams + VAD cuts under data/noise/bench/streams/<cond>/<fe>/ (read by bench_asr.py).
"""

from __future__ import annotations

import argparse
import json
import os
import time
from multiprocessing import Pool

os.environ.setdefault("OMP_NUM_THREADS", "1")

import frontend as F  # noqa: E402

ASR_SESSIONS = 20
ASR_CONDS = {"sach", "cafe@5", "cafe@15", "duong_pho@5", "nha_hang@10", "nguoi_noi@15", "tivi@15"}


def conditions(pilot: bool) -> list[tuple[str, float]]:
    snrs = (0, 10) if pilot else F.SNRS
    return [("sach", 0)] + [(k, s) for k in F.NOISES for s in snrs]


def run_session(args: tuple[str, bool, bool]) -> tuple[list[dict], dict]:
    import torch

    torch.set_num_threads(1)
    sid, pilot, keep = args
    s = F.build_stream(sid)
    rows, timing = [], {}
    for kind, snr in conditions(pilot):
        cond = kind if kind == "sach" else f"{kind}@{snr:g}"
        x = F.mix(s, kind, snr)
        for fe, fn in F.FRONTENDS.items():
            t0 = time.perf_counter()
            y = fn(x)
            timing.setdefault(f"fe:{fe}", [0.0, 0.0])
            timing[f"fe:{fe}"][0] += time.perf_counter() - t0
            timing[f"fe:{fe}"][1] += len(x) / F.SR
            cuts = {}
            for vad, vfn in F.VADS.items():
                t0 = time.perf_counter()
                segs = vfn(y)
                timing.setdefault(f"vad:{vad}", [0.0, 0.0])
                timing[f"vad:{vad}"][0] += time.perf_counter() - t0
                timing[f"vad:{vad}"][1] += len(x) / F.SR
                r = F.score_vad(s, segs)
                rows.append({"sid": sid, "cond": cond, "noise": kind, "snr": snr if kind != "sach" else None,
                             "fe": fe, "vad": vad, **r})
                cuts[vad] = segs
            if keep and cond in ASR_CONDS:
                d = F.OUT / "streams" / cond / fe
                F.write_wav(d / f"{sid}.wav", y)
                (d / f"{sid}.json").write_text(json.dumps({"turns": s.turns, "cuts": cuts}), encoding="utf-8")
    return rows, timing


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    sids = F.pick_sessions(4 if a.pilot else 40)
    keep = set(F.pick_sessions(40)[:: 40 // ASR_SESSIONS][:ASR_SESSIONS]) if not a.pilot else set()
    F._voices()  # build once before forking
    F.OUT.mkdir(parents=True, exist_ok=True)
    out = F.OUT / ("vad_rows_pilot.jsonl" if a.pilot else "vad_rows.jsonl")
    total: dict[str, list[float]] = {}
    with Pool(a.workers) as pool, out.open("w", encoding="utf-8") as f:
        for n, (rows, timing) in enumerate(pool.imap_unordered(run_session, [(s, a.pilot, s in keep) for s in sids]), 1):
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            for k, (sec, aud) in timing.items():
                t = total.setdefault(k, [0.0, 0.0])
                t[0] += sec
                t[1] += aud
            print(f"{n}/{len(sids)} {rows[0]['sid']}", flush=True)
    rtf = {k: {"rtf": round(sec / aud, 4), "audio_s": round(aud)} for k, (sec, aud) in total.items()}
    (F.OUT / ("timing_pilot.json" if a.pilot else "timing.json")).write_text(json.dumps(rtf, indent=1), encoding="utf-8")
    print(json.dumps(rtf, indent=1))


if __name__ == "__main__":
    main()
