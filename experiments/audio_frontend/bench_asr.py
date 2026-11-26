"""ASR on the streams bench_vad.py kept: which audio to give the ASR, and what each VAD's cuts cost.

Runs in the project venv (core.asr, live settings of .env.voice, the live token cap and text cleaning):

    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py run [--sessions 12]
    PYTHONPATH=. .venv/bin/python experiments/audio_frontend/bench_asr.py score

`oracle:<fe>`: each customer turn cut at its true times (+0.2 s) from <fe>'s audio: only the audio changes.
`<asr_fe>+<vad_fe>/<vad>`: the utterances <vad> cut on <vad_fe>'s audio, transcribed from <asr_fe>'s audio, joined per
session (lost / merged / split turns count). asr_fe != vad_fe is the dual path: denoise for the VAD only.
Results: data/noise/bench/asr_results.json (resumable, key cond|sid|mode), scores in asr_scores.json.
"""

from __future__ import annotations

import argparse
import io
import json
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "data" / "noise" / "bench"
ORACLE_FE = ("none", "webrtc", "dfn3")
COMBOS = (  # (asr audio, vad audio, vad)
    ("webrtc", "webrtc", "energy"),  # today: browser NS + energy VAD, ASR on the same audio
    ("webrtc", "webrtc", "silero_gate"),
    ("none", "none", "silero_gate"),
    ("none", "rnnoise", "silero_gate"),
    ("none", "dfn3", "silero_gate"),
    ("dfn3", "dfn3", "silero_gate"),
)


def mode_name(asr_fe: str, vad_fe: str, vad: str) -> str:
    return f"{asr_fe}+{vad_fe}/{vad}"


def cut(path: Path, a: float, b: float) -> bytes:
    with wave.open(str(path)) as w:
        rate, total = w.getframerate(), w.getnframes()
        lo, hi = max(0, int(a * rate)), min(total, int(b * rate))
        w.setpos(lo)
        data = w.readframes(hi - lo)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(rate)
        o.writeframes(data)
    return buf.getvalue()


def references() -> dict[str, dict[int, str]]:
    """Customer turn texts by session and turn idx (the text the TTS read)."""
    from simulator.audio.ground_truth import ASR_DIR, build_dialogue, sku_by_term

    skus = sku_by_term()
    out = {}
    for line in (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        m = json.loads(line)
        d, _ = build_dialogue(m, skus)
        out[m["session_id"]] = {t["idx"]: t["text"] for t in d["turns"] if t["speaker"] == "C"}
    return out


def run(sessions: int) -> None:
    from core.voice.asr import LiveASR
    from eval.runners.asr_noise import voice_config

    asr = LiveASR(voice_config())
    path = BENCH / "asr_results.json"
    res = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    conds = sorted(p.name for p in (BENCH / "streams").iterdir())
    sids = sorted(p.stem for p in (BENCH / "streams" / "sach" / "none").glob("*.wav"))[:sessions]
    gate = {json.loads((BENCH / "streams" / "sach" / "none" / f"{s}.json").read_text())["gate_db"] for s in sids}
    modes = [f"oracle:{f}" for f in ORACLE_FE] + [mode_name(*c) for c in COMBOS]
    jobs = [(c, s, m) for c in conds for s in sids for m in modes if f"{c}|{s}|{m}" not in res]
    print(f"{len(jobs)} jobs, gate {gate}", flush=True)
    t0 = time.perf_counter()
    for n, (cond, sid, mode) in enumerate(jobs, 1):
        d = BENCH / "streams" / cond
        if mode.startswith("oracle:"):
            wav = d / mode.split(":")[1] / f"{sid}.wav"
            meta = json.loads(wav.with_suffix(".json").read_text(encoding="utf-8"))
            texts = [asr._run(cut(wav, t["start"] - 0.2, t["end"] + 0.2)).text for t in meta["turns"]]
        else:
            asr_fe, rest = mode.split("+")
            vad_fe, vad = rest.split("/")
            cuts = json.loads((d / vad_fe / f"{sid}.json").read_text(encoding="utf-8"))["cuts"][vad]
            texts = [asr._run(cut(d / asr_fe / f"{sid}.wav", a, b)).text for a, b, _ in cuts]
        res[f"{cond}|{sid}|{mode}"] = texts
        path.write_text(json.dumps(res, ensure_ascii=False, indent=0), encoding="utf-8")
        if n % 20 == 0 or n == len(jobs):
            print(f"{n}/{len(jobs)} ({time.perf_counter() - t0:.0f}s)", flush=True)


def score() -> None:
    from core.asr import evaluation_standards as es

    res = json.loads((BENCH / "asr_results.json").read_text(encoding="utf-8"))
    refs = references()
    tot: dict[tuple, list[int]] = {}
    for key, texts in res.items():
        cond, sid, mode = key.split("|")
        ref = refs[sid]
        d = es.calculate_wer_details(es.normalize_full(" ".join(ref[i] for i in sorted(ref))), es.normalize_full(" ".join(texts)))
        t = tot.setdefault((cond, mode), [0, 0, 0, 0, 0])
        for j, k in enumerate(("substitutions", "deletions", "insertions", "total_words")):
            t[j] += d[k]
        t[4] += 1
    out = {f"{c}|{m}": {"wer": round(100 * (s + d + i) / n, 2), "sub": s, "del": d, "ins": i, "words": n, "sessions": k}
           for (c, m), (s, d, i, n, k) in sorted(tot.items())}
    (BENCH / "asr_scores.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    conds = sorted({k.split("|")[0] for k in out}, key=lambda c: (c != "sach", c))
    modes = [f"oracle:{f}" for f in ORACLE_FE] + [mode_name(*c) for c in COMBOS]
    print("| Cách | " + " | ".join(conds) + " | TB nhiễu |")
    print("|---|" + "---|" * (len(conds) + 1))
    for m in modes:
        cells = [out.get(f"{c}|{m}") for c in conds]
        noisy = [x for c, x in zip(conds, cells) if x and c != "sach"]
        avg = 100 * sum(x["sub"] + x["del"] + x["ins"] for x in noisy) / max(1, sum(x["words"] for x in noisy))
        print(f"| {m} | " + " | ".join("" if x is None else f"{x['wer']:.1f}" for x in cells) + f" | {avg:.1f} |")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("run", "score"))
    ap.add_argument("--sessions", type=int, default=12)
    a = ap.parse_args()
    run(a.sessions) if a.cmd == "run" else score()


if __name__ == "__main__":
    main()
