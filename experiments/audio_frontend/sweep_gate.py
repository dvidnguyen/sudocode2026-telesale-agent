"""Pick the level gate of silero_gate on dev sessions (not the 40 bench sessions).

    .venv/bin/python sweep_gate.py
"""

from __future__ import annotations

import json
import os
from multiprocessing import Pool

os.environ.setdefault("OMP_NUM_THREADS", "1")

import frontend as F  # noqa: E402
from analyze import agg  # noqa: E402

GATES = (15, 20, 25, 30)
FES = ("webrtc", "dfn3")


def one(sid: str) -> list[dict]:
    import torch

    torch.set_num_threads(1)
    s, rows = F.build_stream(sid), []
    for kind, snr in [("sach", 0)] + [(k, x) for k in F.NOISES for x in F.SNRS]:
        x = F.mix(s, kind, snr)
        for fe in FES:
            y = F.FRONTENDS[fe](x)
            for g in GATES:
                rows.append({"fe": fe, "gate": g, "noise": kind, **F.score_vad(s, F.vad_silero_gate(y, below_db=g))})
    return rows


def main() -> None:
    dev = sorted(set(F.pick_sessions(60)) - set(F.pick_sessions(40)))
    F._voices()
    with Pool(8) as p:
        rows = [r for rs in p.map(one, dev) for r in rs]
    print(f"{len(dev)} phiên dev\n\n| Front-end | Gate dB | Lượt đúng % (nhiễu) | sạch % | Tách % | Dính % |\n|---|---|---|---|---|---|")
    out = {}
    for fe in FES:
        for g in GATES:
            n = agg([r for r in rows if r["fe"] == fe and r["gate"] == g and r["noise"] != "sach"])
            c = agg([r for r in rows if r["fe"] == fe and r["gate"] == g and r["noise"] == "sach"])
            out[f"{fe}|{g}"] = {"noisy": n, "clean": c}
            print(f"| {fe} | {g} | {n['good']:.1f} | {c['good']:.1f} | {n['split']:.1f} | {n['merged']:.1f} |")
    (F.OUT / "sweep_gate.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
