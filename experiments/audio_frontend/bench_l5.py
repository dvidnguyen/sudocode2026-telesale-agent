"""P3 check: do the L5 post-call metrics (core/voice/stream/metrics.py) see what the bench oracle sees?

For each bench stream the live session cuts turns; an "agent" answers each turn `--delay` s after it closed with a
clip of agent speech from the same session. The two channels go through `call_metrics` (no oracle), and are compared
with the oracle scoring of the same cuts: premature (L5) vs split turns (oracle), latency (L5) vs end lag + delay.

    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_l5.py --n 4      # pilot
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import frontend as F  # noqa: E402
from bench_stream import T0_CONDS, sessions  # noqa: E402
from core.voice.stream import StreamConfig, StreamSession, Utterance  # noqa: E402
from core.voice.stream.metrics import call_metrics  # noqa: E402


def agent_clip(sid: str, seconds: float = 1.5) -> np.ndarray:
    rec = F.manifest()[sid]
    x = F.read_wav(F.ASR_DIR / rec["wav"])
    t = next(t for t in rec["turns"] if t["speaker"] == "A" and t["end"] - t["start"] >= seconds)
    return x[int(t["start"] * F.SR): int((t["start"] + seconds) * F.SR)]


def one(job: tuple[str, float, dict]) -> list[dict]:
    sid, delay, over = job
    s, clip, rows = F.build_stream(sid), agent_clip(sid), []
    for kind, snr in T0_CONDS:
        x = F.mix(s, kind, snr)
        sess = StreamSession(StreamConfig(**over), sample_rate=F.SR)
        pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
        utts = [e for i in range(0, len(pcm), 640) for e in sess.push(pcm[i: i + 640]) if isinstance(e, Utterance)]
        utts += [e for e in sess.flush() if isinstance(e, Utterance)]
        agent = np.zeros(len(x) + 3 * F.SR, np.float32)
        for u in utts:
            a = int((u.end_s + delay) * F.SR)
            agent[a: a + len(clip)] += clip[: max(0, len(agent) - a)]
        oracle = F.score_vad(s, [(u.start_s, u.end_s, u.hit_max) for u in utts])
        # Oracle "premature": an utterance closed while its customer turn still had > 0.3 s to go.
        cut = sum(1 for u in utts for t in s.turns if t["start"] < u.last_voiced_s < t["end"] - 0.3)
        # Same latency / talk-over rules on the oracle speech of the clean customer signal (10 ms frames).
        sp = s.speech
        onsets = [u.end_s + delay for u in utts]
        o_lat, o_over, prev = [], 0, 0.0
        for a0 in onsets:
            k = min(len(sp), int((a0 - 0.2) * 100))
            on = np.flatnonzero(sp[int(prev * 100): k])
            if len(on):
                o_lat.append(a0 - (prev + (on[-1] + 1) / 100))
            o_over += bool(sp[int(a0 * 100): int((a0 + 0.2) * 100)].all()) if int(a0 * 100) < len(sp) else 0
            prev = a0 + len(clip) / F.SR
        caller = np.concatenate([x, np.zeros(len(agent) - len(x), np.float32)])
        m = call_metrics(caller, agent)
        rows.append({"sid": sid, "noise": kind, "snr": snr, "split": oracle["split"], "turns": oracle["turns"],
                     "o_lat": o_lat, "o_over": o_over, "cut": cut, "premature": m["premature"], "lat_l5": m["latency_s"],
                     "agent_turns": m["agent_turns"], "talk_over": m["talk_over"]})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--delay", type=float, default=0.8)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    with Pool(a.jobs) as pool:
        rows = [r for rs in pool.map(one, [(s, a.delay, {}) for s in sessions("test", a.n)]) for r in rs]
    lat_oracle = [x for r in rows for x in r["o_lat"]]
    lat_l5 = [x for r in rows for x in r["lat_l5"]]
    out = {
        "streams": len(rows), "turns": sum(r["turns"] for r in rows),
        "oracle_split_turns": sum(r["split"] for r in rows),
        "oracle_premature_utts": sum(r["cut"] for r in rows),
        "l5_premature": sum(r["premature"] for r in rows),
        "oracle_talk_over": sum(r["o_over"] for r in rows),
        "l5_talk_over": sum(r["talk_over"] for r in rows),
        "oracle_latency_median_s": round(float(np.median(lat_oracle)), 3),
        "l5_latency_median_s": round(float(np.median(lat_l5)), 3),
        "oracle_latency_p95_s": round(float(np.percentile(lat_oracle, 95)), 3),
        "l5_latency_p95_s": round(float(np.percentile(lat_l5, 95)), 3),
        "per_condition": {f"{k}@{s}": {"oracle_cut": sum(r["cut"] for r in rows if (r["noise"], r["snr"]) == (k, s)),
                                       "premature": sum(r["premature"] for r in rows if (r["noise"], r["snr"]) == (k, s))}
                          for k, s in T0_CONDS},
    }
    (F.OUT / "stream").mkdir(parents=True, exist_ok=True)
    (F.OUT / "stream" / f"l5_check_n{a.n}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
