"""ASR on clean and noisy audio of the same sessions (measure only, core.asr is used as it is).

    PYTHONPATH=. python -m eval.runners.asr_noise build
    PYTHONPATH=. python -m eval.runners.asr_noise run --pilot      # one pair per noise kind and level
    PYTHONPATH=. python -m eval.runners.asr_noise run              # all 45 pairs; finished files are skipped
    PYTHONPATH=. python -m eval.runners.asr_noise run --turns --pilot
    PYTHONPATH=. python -m eval.runners.asr_noise score [--turns] [--speaker C]
    PYTHONPATH=. python -m eval.runners.asr_noise run --split      # cut on silence, as asr_hypotheses does (no ground truth)
    PYTHONPATH=. python -m eval.runners.asr_noise btc [--turns]    # D01–D04 against BTC's ground_truth.json
    (add `--set btc` to run / score for BTC's D01–D04: clean, and with the noise recipe of BTC's make_audio.py)

Pairs: the sessions of data/asr_team/noise.jsonl, the clean WAV (`S028`) and its noisy WAV (`S028__n`), with one ground
truth built by simulator.audio.ground_truth. `noisy` is BTC's flag, so reference_eval.wer_cer reports wer_clean / wer_noisy.
Written to data/asr_team/noise_eval/ (data/asr_team/ground_truth.json is not touched).
Runs go to runs/core-whisper-turbo* or runs/core-whisper-cpp*, after ASR_BACKEND.
ASR: the ASR_* values of .env.voice, default prompt, no per-session terms. Both sides get the same ffmpeg 16 kHz resampling.
`--turns` cuts each WAV at the ground-truth turn times and uses the live token cap: the closest to a phone call, but with
perfect segmentation; the whole file is how BTC scores dialogues. `--speaker C` keeps the customer's turns only: what the
voice agent really listens to (its own speech is never transcribed).
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import statistics
import subprocess
import tempfile
import time
import wave
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

from eval.runners.score_asr import CANON_RULE, _call_date, _values, _wer_cer, canon
from simulator.audio.btc_set import btc_noise
from simulator.audio.ground_truth import ASR_DIR, build_dialogue, sku_by_term

ROOT = Path(__file__).resolve().parents[2]
OUT = ASR_DIR / "noise_eval"
CACHE = ASR_DIR / "audio16k" / "noise_eval"  # git-ignored
CONFIGS = {"whisper_cpp": "core-whisper-cpp", "whisper_turbo": "core-whisper-turbo"}  # run folder per ASR backend


def noise_rows(audio_set: str = "team") -> dict[str, dict]:
    if audio_set == "btc":
        btc = json.loads((ASR_DIR.parent / "asr_btc" / "ground_truth.json").read_text(encoding="utf-8"))["dialogues"]
        return {d["id"]: {"session_id": d["id"], "kind": "btc_hong_dien_thoai", "region": d["customer_region"]} for d in btc}
    return {r["session_id"]: r for r in map(json.loads, (ASR_DIR / "noise.jsonl").read_text(encoding="utf-8").splitlines())}


def base_id(entry: str) -> str:
    return entry.removesuffix("__n")


def level_of(row: dict) -> str:
    if "seed" not in row:
        return ""
    return f"{row['snr_db']} dB" if row["kind"] == "duong_pho" else f"mất gói {row['loss']:.0%}"


def build() -> None:
    manifest = {m["session_id"]: m for m in map(json.loads, (ASR_DIR / "manifest.jsonl").read_text(encoding="utf-8").splitlines())}
    skus, dialogues = sku_by_term(), []
    for sid in noise_rows():
        d, _ = build_dialogue(manifest[sid], skus)
        dialogues += [d, {**d, "id": f"{sid}__n", "noisy": True, "audio": f"audio_noisy/{sid}.wav"}]
    btc = json.loads((ASR_DIR.parent / "asr_btc" / "ground_truth.json").read_text(encoding="utf-8"))["dialogues"]
    for d in btc:
        source = f"../asr_btc/{'audio_clean' if d['noisy'] else 'audio'}/{d['id']}.wav"
        btc_noise(ASR_DIR / source, ASR_DIR / "audio_noisy" / f"{d['id']}.wav")
        dialogues += [{**d, "noisy": False, "audio": source},
                      {**d, "id": f"{d['id']}__n", "noisy": True, "audio": f"audio_noisy/{d['id']}.wav"}]
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "ground_truth.json").write_text(json.dumps({
        "description": "Cặp sạch / nhiễu của cùng phiên: <id> là bản sạch, <id>__n là bản nhiễu (data/asr_team/noise.jsonl). "
                       "Đáp án dựng bằng simulator.audio.ground_truth từ spoken_text đã đưa vào TTS.",
        "canonicalization": CANON_RULE, "dialogues": dialogues}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(dialogues)} dialogues, {sum(d['duration_sec'] for d in dialogues) / 60:.1f} min")


def ground_truth() -> dict[str, dict]:
    return {d["id"]: d for d in json.loads((OUT / "ground_truth.json").read_text(encoding="utf-8"))["dialogues"]}


def pilot_ids() -> list[str]:
    seen, out = set(), []
    for sid, row in sorted(noise_rows().items()):
        if (key := (row["kind"], level_of(row))) not in seen:
            seen.add(key)
            out.append(sid)
    return out


def to_16k(entry: str, source: str) -> Path:
    out = CACHE / f"{entry}.wav"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ASR_DIR / source), "-ac", "1", "-ar", "16000", str(out)],
                       check=True)
    return out


def cut(path: Path, start: float, end: float, pad: float = 0.2) -> bytes:
    with wave.open(str(path)) as w:
        rate, total = w.getframerate(), w.getnframes()
        a, b = max(0, int((start - pad) * rate)), min(total, int((end + pad) * rate))
        w.setpos(a)
        data = w.readframes(b - a)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as o:
        o.setnchannels(1)
        o.setsampwidth(2)
        o.setframerate(rate)
        o.writeframes(data)
    return buf.getvalue()


def voice_config():
    from dotenv import dotenv_values

    from core.asr.config import ASRConfig

    return ASRConfig.from_env({k: v for k, v in dotenv_values(ROOT / ".env.voice").items() if k.startswith("ASR_") and v})


def run_name() -> str:
    """Folder of this backend's runs, so one backend never resumes or overwrites another's results."""
    return CONFIGS[voice_config().backend]


def suffix(turns: bool, split: bool) -> str:
    return "-split" if split else "-turns" if turns else ""


def run(ids: list[str], turns: bool, split: bool = False) -> None:
    from core.asr.service import ASRService
    from core.voice.asr import token_cap

    gt, config = ground_truth(), voice_config()
    service = ASRService(config=config)
    run_dir = OUT / "runs" / (run_name() + suffix(turns, split))
    run_dir.mkdir(parents=True, exist_ok=True)
    done_path = run_dir / "results.json"
    results = json.loads(done_path.read_text(encoding="utf-8")) if done_path.exists() else {}
    entries = [e for sid in ids for e in (sid, f"{sid}__n")]
    prompt = None
    for n, entry in enumerate(entries):
        if entry in results:
            continue
        wav = to_16k(entry, gt[entry]["audio"])
        if split:
            from eval.runners.asr_hypotheses import load_16k, piece, split_on_silence

            x = load_16k(wav)
            pieces = [(i, piece(x, a, b)) for i, (a, b) in enumerate(split_on_silence(x), 1)]
        else:
            pieces = [(t["idx"], cut(wav, t["start"], t["end"])) for t in gt[entry]["turns"]] if turns else [(0, wav)]
        if prompt is None:  # model load is not timed
            service.transcribe(pieces[0][1])
        texts, sec = [], 0.0
        for idx, audio in pieces:
            if turns or split:
                seconds = (len(audio) - 44) / 32_000
                service.transcriber.config = replace(config, max_new_tokens=token_cap(seconds))
            t0 = time.perf_counter()
            res = service.transcribe(audio)
            took = time.perf_counter() - t0
            sec += took
            if res.status != "success":
                raise SystemExit(f"{entry} {idx}: {res.error}")
            prompt = res.metadata.get("initial_prompt") or ""
            texts.append({"idx": idx, "text": res.raw_text.strip(), "asr_sec": round(took, 2)})
        results[entry] = {"text": " ".join(t["text"] for t in texts), "asr_sec": round(sec, 2),
                          "audio_sec": round(gt[entry]["duration_sec"], 2),
                          "wav_sha1": hashlib.sha1((ASR_DIR / gt[entry]["audio"]).read_bytes()).hexdigest()[:12],
                          **({"turns": texts} if turns or split else {})}
        done_path.write_text(json.dumps(results, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"{n + 1}/{len(entries)} {entry} {results[entry]['audio_sec']}s in {sec:.1f}s", flush=True)
    if prompt is None:
        return
    head = subprocess.run(["git", "log", "-1", "--format=%h", "--", "core/asr"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    device = str(getattr(getattr(service.transcriber, "_pipe", None), "device", ""))
    (run_dir / "meta.json").write_text(json.dumps({
        "config": {k: (Path(v).name if k == "model_name" else v) for k, v in asdict(config).items() if k != "supported_formats"},
        "prompt": prompt, "device": device, "core_asr_commit": head, "segmentation": "silence" if split else "ground-truth turns" if turns else "whole file"},
        ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


# ------------------------------------------------------------------------------------------------ scoring
def invented(text: str) -> list[str]:
    """Subtitle credits Whisper invents (production list plus the broad one of the Whisper normalizer)."""
    from core.normalization.whisper_normalizer import _HALLUCINATION_PATTERNS
    from core.voice.asr import _HALLUCINATIONS

    found = [m.group(0) for rx in (_HALLUCINATIONS, _HALLUCINATION_PATTERNS) for m in rx.finditer(text)]
    return sorted({re.sub(r"\s+", " ", f).strip()[:80] for f in found if f.strip()})


def btc_score(entries: list[str], gt: dict, hyps: dict) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "ground_truth.json").write_text(json.dumps(
            {"dialogues": [{**gt[e], "full_text": canon(gt[e]["full_text"])} for e in entries]}, ensure_ascii=False), encoding="utf-8")
        Path(tmp, "hypotheses.json").write_text(json.dumps(
            {e: {"text": canon(hyps[e]["text"]), "entities": hyps[e]["entities"]} for e in entries}, ensure_ascii=False), encoding="utf-8")
        return _wer_cer()(tmp)


def team_score(entries: list[str], gt: dict, raw: dict, heard: dict) -> dict:
    """core.asr.evaluation_standards: pooled raw / normalized WER and CER, entity slots and instances."""
    from core.asr import evaluation_standards as es

    tot: dict[str, Counter] = {k: Counter() for k in ("raw_wer", "raw_cer", "norm_wer", "norm_cer")}
    slots = [0, 0]
    inst: dict[str, list[int]] = {}
    for e in entries:
        for name, norm in (("raw", es.normalize_raw), ("norm", es.normalize_full)):
            ref, hyp = norm(gt[e]["full_text"]), norm(raw[e])
            tot[f"{name}_wer"].update({k: v for k, v in es.calculate_wer_details(ref, hyp).items() if k != "wer"})
            tot[f"{name}_cer"].update({k: v for k, v in es.calculate_cer_details(ref, hyp).items() if k != "cer"})
        for key, vals in _values(gt[e]["entities"]).items():
            r = es.evaluate_entity_slot(key, vals, heard[e].get(key, []))
            slots[0] += r["slot_match"]
            slots[1] += 1
            i = inst.setdefault(key, [0, 0])
            i[0] += r["instance_matches"]
            i[1] += r["instance_total"]
    out: dict = {}
    for k, c in tot.items():
        n = c["total_words"] or c["total_chars"]
        out[k] = round(100 * (c["substitutions"] + c["deletions"] + c["insertions"]) / n, 2)
        if k == "norm_wer":
            out["norm_wer_parts"] = {p: round(100 * c[p] / n, 2) for p in ("substitutions", "deletions", "insertions")}
    out["entity_slot"] = round(100 * slots[0] / slots[1], 1)
    ok, n = (sum(v[j] for v in inst.values()) for j in (0, 1))
    out["entity_instance"], out["entity_instances"] = round(100 * ok / n, 1), n
    out["by_key"] = {k: {"found": v[0], "n": v[1], "pct": round(100 * v[0] / v[1], 1)} for k, v in sorted(inst.items()) if v[1]}
    return out


def customer_only(gt: dict, results: dict) -> tuple[dict, dict]:
    """Ground truth and transcripts of the customer's turns only (needs a turn run)."""
    g2, r2 = {}, {}
    for e, d in gt.items():
        if e not in results:
            continue
        own = [t for t in d["turns"] if t["speaker"] == "C"]
        ents: dict[str, list] = {}
        for t in own:
            for k, vals in _values(t["entities"]).items():
                ents.setdefault(k, []).extend(v for v in vals if v not in ents.get(k, []))
        idx = {t["idx"] for t in own}
        pieces = [t for t in results[e]["turns"] if t["idx"] in idx]
        sec = round(sum(t["end"] - t["start"] for t in own), 2)
        g2[e] = {**d, "turns": own, "full_text": " ".join(t["text"] for t in own), "entities": ents}
        r2[e] = {**results[e], "turns": pieces, "text": " ".join(t["text"] for t in pieces), "audio_sec": sec,
                 "asr_sec": results[e]["asr_sec"] * sec / results[e]["audio_sec"]}  # share of the session's time
    return g2, r2


def ci95(entries: list[str], per: dict, n: int = 2000) -> list[float]:
    """95% interval of the pooled WER, resampling sessions."""
    rng = random.Random(2026)
    pairs = [(per[e]["errors"], per[e]["words"]) for e in entries]
    vals = sorted(100 * sum(a for a, _ in s) / sum(b for _, b in s) for s in (rng.choices(pairs, k=len(pairs)) for _ in range(n)))
    return [round(vals[int(n * 0.025)], 1), round(vals[int(n * 0.975)], 1)]


def score(turns: bool, speaker: str = "", audio_set: str = "team", split: bool = False) -> dict:
    from core.agent.normalize import normalize_text
    from core.speech import normalize
    from core.speech.entities import extract_entities
    from core.speech.itn import itn
    from core.voice.asr import clean

    run_dir = OUT / "runs" / (run_name() + suffix(turns, split))
    results = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    gt, rows, skus = ground_truth(), noise_rows(audio_set), sku_by_term()
    if speaker == "C":
        gt, results = customer_only(gt, results)
    sids = [s for s in rows if s in results and f"{s}__n" in results]

    def prepare(pick) -> tuple[dict, dict, dict]:
        raw = {e: pick(results[e]) for s in sids for e in (s, f"{s}__n")}
        heard = {e: _values(extract_entities(itn(t), _call_date(base_id(e)), skus)) for e, t in raw.items()}
        hyps = {e: {"text": normalize(t, "bac").text, "entities": {k: v[0] for k, v in heard[e].items()}} for e, t in raw.items()}
        return raw, heard, hyps

    raw, heard, hyps = prepare(lambda r: r["text"])
    # what the voice channel hands on: invented credits stripped (per utterance when the run has turns)
    cleaned, heard_c, hyps_c = prepare(lambda r: " ".join(clean(t["text"]) for t in r["turns"]) if "turns" in r else clean(r["text"]))
    # ...then the normalisation every customer turn gets before the agent reads it
    agent, heard_a, _ = prepare(lambda r: " ".join(normalize_text(clean(t["text"]), "whisper_turbo") for t in r["turns"] if clean(t["text"]))
                                if "turns" in r else normalize_text(clean(r["text"]), "whisper_turbo"))
    tag = f"{'-customer' if speaker else ''}{'-btc' if audio_set == 'btc' else ''}"
    (run_dir / f"hypotheses{tag}.json").write_text(json.dumps(hyps, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    per: dict[str, dict] = {}
    both = btc_score([e for s in sids for e in (s, f"{s}__n")], gt, hyps)
    for e, v in both["per_dialogue"].items():
        ref, hyp = len(gt[e]["full_text"].split()), len(hyps[e]["text"].split())
        per[e] = {"wer": v["wer"], "cer": v["cer"], "words": ref, "errors": round(v["wer"] * ref / 100, 2), "word_ratio": round(hyp / ref, 2), "invented": invented(raw[e]),
                  "rtf": round(results[e]["asr_sec"] / results[e]["audio_sec"], 2)}

    def group(ids: list[str]) -> dict:
        out: dict = {"pairs": len(ids)}
        for name, entries in (("clean", ids), ("noisy", [f"{s}__n" for s in ids])):
            b, bc = btc_score(entries, gt, hyps), btc_score(entries, gt, hyps_c)
            out[name] = {"WER": b["WER"], "WER_ci95": ci95(entries, per), "CER": b["CER"], "btc_entity": b["entity_accuracy"], "n_entities": b["n_entities"],
                         "wer_mean": round(statistics.mean(per[e]["wer"] for e in entries), 1),
                         "wer_median": round(statistics.median(per[e]["wer"] for e in entries), 1),
                         "WER_after_clean": bc["WER"], "team": team_score(entries, gt, raw, heard),
                         "team_after_clean_entity": team_score(entries, gt, cleaned, heard_c)["entity_instance"],
                         "agent_entity": team_score(entries, gt, agent, heard_a)["entity_instance"],
                         "agent_by_key": team_score(entries, gt, agent, heard_a)["by_key"],
                         "files_invented_after_clean": sum(bool(invented(cleaned[e])) for e in entries),
                         "files_invented": sum(bool(per[e]["invented"]) for e in entries),
                         "files_cut": sum(per[e]["word_ratio"] < 0.7 for e in entries),
                         "files_repeated": sum(per[e]["word_ratio"] > 1.3 for e in entries),
                         "audio_min": round(sum(results[e]["audio_sec"] for e in entries) / 60, 1),
                         "rtf": round(sum(results[e]["asr_sec"] for e in entries) / sum(results[e]["audio_sec"] for e in entries), 3)}
        delta = [per[f"{s}__n"]["wer"] - per[s]["wer"] for s in ids]
        out["delta_wer_median"], out["worse"] = round(statistics.median(delta), 1), sum(d > 0 for d in delta)
        return out

    report = {"pairs": len(sids), "canonicalization": CANON_RULE, "btc_wer_clean": both["wer_clean"], "btc_wer_noisy": both["wer_noisy"],
              "all": group(sids), "kind": {}, "level": {}, "region": {}}
    for kind in sorted({rows[s]["kind"] for s in sids}):
        report["kind"][kind] = group([s for s in sids if rows[s]["kind"] == kind])
        for lv in sorted({level_of(rows[s]) for s in sids if rows[s]["kind"] == kind}):
            report["level"][f"{kind} {lv}"] = group([s for s in sids if rows[s]["kind"] == kind and level_of(rows[s]) == lv])
    for region in sorted({rows[s]["region"] for s in sids}):
        report["region"][region] = group([s for s in sids if rows[s]["region"] == region])
    report["per_file"] = per
    (run_dir / f"score{tag}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


def btc_official(turns: bool, split: bool = False) -> dict:
    """D01–D04 as BTC marks them (D02 noisy) against BTC's own ground_truth.json, file unchanged; `canon` = with the
    dialect rule of the team scorer. Entities: first value per key, as the other runs."""
    from core.speech import normalize
    from core.speech.entities import extract_entities
    from core.speech.itn import itn
    from simulator.audio.btc_set import BTC_GT

    run_dir = OUT / "runs" / (run_name() + suffix(turns, split))
    results = json.loads((run_dir / "results.json").read_text(encoding="utf-8"))
    gt, skus = json.loads(BTC_GT.read_text(encoding="utf-8")), sku_by_term()
    picked = {d["id"]: f"{d['id']}__n" if d["noisy"] else d["id"] for d in gt["dialogues"]}
    hyps, heard = {}, {}
    for sid, entry in picked.items():
        raw = results[entry]["text"]
        heard[sid] = _values(extract_entities(itn(raw), _call_date(sid), skus))
        hyps[sid] = {"text": normalize(raw, "bac").text, "entities": {k: v[0] for k, v in heard[sid].items()}, "raw": raw}
    out: dict = {}
    for name, fix in (("as_is", lambda t: t), ("canon", canon)):
        with tempfile.TemporaryDirectory() as tmp:
            g = {**gt, "dialogues": [{**d, "full_text": fix(d["full_text"])} for d in gt["dialogues"]]}
            Path(tmp, "ground_truth.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
            Path(tmp, "hypotheses.json").write_text(json.dumps(
                {k: {"text": fix(v["text"]), "entities": v["entities"]} for k, v in hyps.items()}, ensure_ascii=False), encoding="utf-8")
            out[name] = _wer_cer()(tmp)
    out["entities"] = {d["id"]: {"btc": d["entities"], "heard": heard[d["id"]]} for d in gt["dialogues"]}
    out["raw"] = {k: v["raw"] for k, v in hyps.items()}
    out["invented"] = {k: invented(v["raw"]) for k, v in hyps.items()}
    (run_dir / "score-btc-official.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out


def show(report: dict) -> None:
    print(f"pairs {report['pairs']} | BTC wer_clean {report['btc_wer_clean']} wer_noisy {report['btc_wer_noisy']} (mean per dialogue)")
    for name, g in [("all", report["all"]), *report["kind"].items(), *report["level"].items(), *report["region"].items()]:
        for side in ("clean", "noisy"):
            s = g[side]
            print(f"{name:26s} {side:5s} n={g['pairs']:2d} WER {s['WER']:5.1f} CER {s['CER']:5.1f} med {s['wer_median']:5.1f} "
                  f"BTC-ent {s['btc_entity']:5.1f} inst {s['team']['entity_instance']:5.1f} "
                  f"bịa {s['files_invented']} cụt {s['files_cut']} lặp {s['files_repeated']} RTF {s['rtf']}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("action", choices=["build", "run", "score", "btc"])
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--turns", action="store_true", help="transcribe turn by turn (ground-truth cuts)")
    ap.add_argument("--split", action="store_true", help="cut on silence (eval.runners.asr_hypotheses), no ground-truth times")
    ap.add_argument("--speaker", choices=["", "C"], default="", help="score the customer's turns only (with --turns)")
    ap.add_argument("--set", choices=["team", "btc"], default="team")
    a = ap.parse_args()
    if a.action == "build":
        build()
    elif a.action == "run":
        run(pilot_ids() if a.pilot else list(noise_rows(a.set)), a.turns, a.split)
    elif a.action == "btc":
        o = btc_official(a.turns, a.split)
        for name in ("as_is", "canon"):
            print(name, {k: o[name][k] for k in ("WER", "CER", "entity_accuracy", "n_entities", "wer_clean", "wer_noisy")},
                  {k: v["wer"] for k, v in o[name]["per_dialogue"].items()})
    else:
        show(score(a.turns, a.speaker, a.set, a.split))


if __name__ == "__main__":
    main()
