"""Tables from vad_rows.jsonl (and asr_rows.json when present), as markdown.

    .venv/bin/python analyze.py [--pilot]
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict

import frontend as F

FE = ("none", "webrtc", "rnnoise", "dfn3")
VAD = ("energy", "silero", "silero_gate")


def agg(rows: list[dict]) -> dict:
    s = defaultdict(float)
    lat: list[float] = []
    for r in rows:
        for k in ("turns", "good", "missed", "split", "merged", "clipped", "false_trig", "tp", "fp", "fn"):
            s[k] += r[k]
        lat += r["end_lat"]
    t = s["turns"] or 1
    p = s["tp"] / (s["tp"] + s["fp"] or 1)
    rc = s["tp"] / (s["tp"] + s["fn"] or 1)
    return {"good": 100 * s["good"] / t, "missed": 100 * s["missed"] / t, "split": 100 * s["split"] / t,
            "merged": 100 * s["merged"] / t, "clipped": 100 * s["clipped"] / t,
            "ft_per_turn": s["false_trig"] / t, "f1": 100 * 2 * p * rc / (p + rc or 1),
            "lat_med": statistics.median(lat) if lat else float("nan")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pilot", action="store_true")
    a = ap.parse_args()
    rows = [json.loads(x) for x in (F.OUT / ("vad_rows_pilot.jsonl" if a.pilot else "vad_rows.jsonl")).open()]
    print(f"{len({r['sid'] for r in rows})} phiên, {sum(r['turns'] for r in rows if r['fe'] == 'none' and r['vad'] == 'energy' and r['cond'] == 'sach')} lượt khách\n")

    print("## Tổng (mọi noise, mọi SNR, không tính sạch)\n")
    print("| Front-end | VAD | Lượt đúng % | Mất lượt % | Tách % | Dính / chạy 30 s % | Cắt đầu % | Bắt nhầm / lượt | F1 khung % | Trễ chốt (trung vị, s) |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for fe in FE:
        for v in VAD:
            g = agg([r for r in rows if r["fe"] == fe and r["vad"] == v and r["noise"] != "sach"])
            print(f"| {fe} | {v} | {g['good']:.1f} | {g['missed']:.1f} | {g['split']:.1f} | {g['merged']:.1f} | {g['clipped']:.1f} | "
                  f"{g['ft_per_turn']:.2f} | {g['f1']:.1f} | {g['lat_med']:.2f} |")

    for metric, title in (("good", "Lượt đúng % theo SNR"),):
        print(f"\n## {title}\n")
        snrs = sorted({r["snr"] for r in rows if r["snr"] is not None})
        print("| Front-end | VAD | sạch | " + " | ".join(f"{s} dB" for s in snrs) + " |")
        print("|---|---|---|" + "---|" * len(snrs))
        for fe in FE:
            for v in VAD:
                sub = [r for r in rows if r["fe"] == fe and r["vad"] == v]
                cells = [agg([r for r in sub if r["noise"] == "sach"])[metric]] + [agg([r for r in sub if r["snr"] == s])[metric] for s in snrs]
                print(f"| {fe} | {v} | " + " | ".join(f"{c:.1f}" for c in cells) + " |")

    print("\n## Lượt đúng % theo loại noise (mọi SNR)\n")
    noises = [n for n in F.NOISES if any(r["noise"] == n for r in rows)]
    print("| Front-end | VAD | " + " | ".join(noises) + " |")
    print("|---|---|" + "---|" * len(noises))
    for fe in FE:
        for v in VAD:
            sub = [r for r in rows if r["fe"] == fe and r["vad"] == v]
            print(f"| {fe} | {v} | " + " | ".join(f"{agg([r for r in sub if r['noise'] == n])['good']:.1f}" for n in noises) + " |")


if __name__ == "__main__":
    main()
