"""Streaming voice input (core/voice/stream) on the bench streams, fed in 20 ms chunks as a call would deliver them.

    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_stream.py --t0                 # T0: old vs new
    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_stream.py --set dev --grid \
        --cfg endpointer=dual_gate --cfg hold_gate_db=25                                         # T2 sweep point

Runs with the project venv (onnxruntime + scipy), not the bench venv. Scoring = bench `score_vad` (turn-level).
Writes one JSON summary per run under data/noise/bench/stream/ (git-ignored).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import fields
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import frontend as F  # noqa: E402
from core.voice.stream import StreamConfig, StreamSession, Utterance  # noqa: E402

T0_CONDS = [("sach", 0), ("cafe", 5), ("cafe", 15), ("duong_pho", 5), ("nha_hang", 10), ("nguoi_noi", 15), ("tivi", 15)]
OUT = F.OUT / "stream"


def grid() -> list[tuple[str, float]]:
    return [("sach", 0)] + [(k, s) for k in F.NOISES for s in F.SNRS]


def sessions(which: str, n: int | None) -> list[str]:
    test = F.pick_sessions(40)
    picked = test if which == "test" else [s for s in F.pick_sessions(60) if s not in set(test)]
    return picked[:n] if n else picked


def run_new(x: np.ndarray, cfg: StreamConfig) -> list[tuple[float, float, bool]]:
    s = StreamSession(cfg, sample_rate=F.SR)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    ev = [e for i in range(0, len(pcm), 640) for e in s.push(pcm[i: i + 640])] + s.flush()
    return [(u.start_s, u.end_s, u.hit_max) for u in ev if isinstance(u, Utterance)]


def run_old(x: np.ndarray, cfg: StreamConfig) -> list[tuple[float, float, bool]]:
    from legacy_stream_frontend import FrontendConfig, StreamFrontend, Utterance as OldUtt

    fe = StreamFrontend(FrontendConfig(denoise=cfg.denoise, vad=cfg.vad, gate_db=cfg.gate_db), sample_rate=F.SR)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    ev = [e for i in range(0, len(pcm), 640) for e in fe.push(pcm[i: i + 640])] + fe.flush()
    return [(u.start_s, u.end_s, u.hit_max) for u in ev if isinstance(u, OldUtt)]


def one(job: tuple[str, list, str, dict]) -> list[dict]:
    sid, conds, impl, over = job
    cfg = StreamConfig(**over)
    s = F.build_stream(sid)
    rows = []
    for kind, snr in conds:
        segs = (run_old if impl == "old" else run_new)(F.mix(s, kind, snr), cfg)
        r = F.score_vad(s, segs)
        rows.append({"sid": sid, "noise": kind, "snr": snr, **{k: v for k, v in r.items() if k not in ("tp", "fp", "fn")}})
    return rows


def summary(rows: list[dict]) -> dict:
    def agg(rs: list[dict]) -> dict:
        n = sum(r["turns"] for r in rs) or 1
        lat = [x for r in rs for x in r["end_lat"]]
        return {"turns": n, "good": sum(r["good"] for r in rs), "good_pct": round(100 * sum(r["good"] for r in rs) / n, 1),
                "split_pct": round(100 * sum(r["split"] for r in rs) / n, 1),
                "merged_pct": round(100 * sum(r["merged"] for r in rs) / n, 1),
                "clipped_pct": round(100 * sum(r["clipped"] for r in rs) / n, 1),
                "missed_pct": round(100 * sum(r["missed"] for r in rs) / n, 1),
                "end_lat_med_s": round(float(np.median(lat)), 2) if lat else None}

    people = ("nguoi_noi", "tivi")
    return {
        "all": agg(rows),
        "clean": agg([r for r in rows if r["noise"] == "sach"]),
        "noisy": agg([r for r in rows if r["noise"] != "sach"]),
        "bg_noise_snr>=10": agg([r for r in rows if r["noise"] in F.DEMAND and r["snr"] >= 10]),
        "noise_snr>=10": agg([r for r in rows if r["noise"] != "sach" and r["snr"] >= 10]),
        "people_tv": agg([r for r in rows if r["noise"] in people]),
        "bg_noise_0-5": agg([r for r in rows if r["noise"] in F.DEMAND and r["snr"] <= 5]),
    }


def parse_cfg(items: list[str]) -> dict:
    types = {f.name: f.type for f in fields(StreamConfig)}
    out = {}
    for it in items:
        k, v = it.split("=", 1)
        t = types[k]
        out[k] = v.lower() in ("1", "true") if t in (bool, "bool") else float(v) if t in (float, "float") else int(v) if t in (int, "int") else v
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--t0", action="store_true", help="T0: old StreamFrontend vs new session, 10 test sessions × 7 conditions")
    ap.add_argument("--set", default="test", choices=("test", "dev"))
    ap.add_argument("--n", type=int, default=None, help="first n sessions of the set (pilot)")
    ap.add_argument("--grid", action="store_true", help="clean + 8 noises × 5 SNR (default: the 7 T0 conditions)")
    ap.add_argument("--impl", default="new", choices=("new", "old"))
    ap.add_argument("--cfg", action="append", default=[], help="StreamConfig override, key=value")
    ap.add_argument("--name", default=None)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    over = parse_cfg(a.cfg)
    conds = grid() if a.grid else T0_CONDS
    sids = sessions(a.set, 10 if a.t0 and not a.n else a.n)
    impls = ("old", "new") if a.t0 else (a.impl,)
    OUT.mkdir(parents=True, exist_ok=True)
    result = {"set": a.set, "sessions": len(sids), "conditions": len(conds), "cfg": over}
    for impl in impls:
        t = time.time()
        with Pool(a.jobs) as pool:
            rows = [r for rs in pool.map(one, [(s, conds, impl, over) for s in sids]) for r in rs]
        result[impl] = summary(rows)
        result[impl]["seconds"] = round(time.time() - t, 1)
        print(impl, json.dumps(result[impl]["all"]), f"{result[impl]['seconds']} s", flush=True)
    name = a.name or ("t0" if a.t0 else "_".join([a.set, "grid" if a.grid else "t0conds"] + [c.replace("=", "") for c in a.cfg]))
    (OUT / f"{name}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
