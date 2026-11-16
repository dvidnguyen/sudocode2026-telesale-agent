"""Score a raw ASR run (data/asr_team/runs/<config>/) against the team ground truth.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS python -m eval.runners.score_asr --config phowhisper-medium

Steps:
1. hypotheses.json in the run dir: text = TN(raw) so digits become words like the ground truth;
   entities = ITN(raw) (one value per key, as BTC expects at dialogue level).
2. WER / CER / entity accuracy with BTC's wer_cer, on temp copies where both sides get the same
   dialect canonicalization (ngàn -> nghìn, "trăm lẻ" -> "trăm linh"); ground_truth.json is not touched.
3. Extra: entity recall per key over every labelled value, before and after ITN; ASR seconds per audio
   minute; most frequent word substitutions. Results split by subset (select / held-out / hard-case).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import tempfile
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

from core.speech import normalize
from core.speech.entities import extract_entities
from core.speech.itn import itn
from simulator.audio.ground_truth import ASR_DIR, DEV_DIR, sku_by_term

ROOT = Path(__file__).resolve().parents[2]
REFERENCE_EVAL = ROOT / "BTC-Data-Vong1-TEAMS" / "eval" / "reference_eval.py"
SELECT = ["S002", "S011", "S012", "S023", "S040", "S003", "S004", "S015", "S036", "S090"]

CANON_RULE = ("Ngoài normalization_rule của BTC, cả đáp án lẫn hypotheses đổi về một dạng vùng miền trước khi tính: "
              "ngàn → nghìn, 'trăm lẻ' → 'trăm linh'. Kết quả ASR thô chạy TN (chữ số → chữ, đọc kiểu Bắc) trước khi so.")


def _wer_cer():
    spec = importlib.util.spec_from_file_location("reference_eval", REFERENCE_EVAL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.wer_cer


def canon(text: str) -> str:
    """Same dialect form on both sides: ngàn -> nghìn, trăm lẻ -> trăm linh."""
    text = re.sub(r"(?<!\w)ngàn(?!\w)", "nghìn", text, flags=re.I)
    return re.sub(r"(?<!\w)trăm lẻ(?!\w)", "trăm linh", text, flags=re.I)


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", " ", text.lower()).split()


def _values(ents: dict) -> dict[str, list]:
    return {k: (v if isinstance(v, list) else [v]) for k, v in ents.items()}


def subset_of(session_id: str, journey: str) -> str:
    if session_id in SELECT:
        return "select"
    return "hard" if journey >= "J051" else "heldout"


# BTC's reference date ("hôm nay" of all BTC data): call date of D01–D04, which have no dev session.
BTC_REFERENCE_DATE = "2026-10-15"
SETS = {"team": ASR_DIR, "btc": ASR_DIR.parent / "asr_btc"}


def _call_date(session_id: str) -> str:
    found = next(DEV_DIR.glob(f"*/{session_id}.json"), None)
    return json.loads(found.read_text(encoding="utf-8"))["call_date"] if found else BTC_REFERENCE_DATE


def score(config: str, audio_set: str = "team") -> dict:
    base = SETS[audio_set]
    run = base / "runs" / config
    gt = json.loads((base / "ground_truth.json").read_text(encoding="utf-8"))
    timing = json.loads((run / "timing.json").read_text())
    skus = sku_by_term()
    dialogues = {d["id"]: d for d in gt["dialogues"] if (run / f"{d['id']}.txt").exists()}

    hyps, per = {}, {}
    for sid, d in dialogues.items():
        raw = (run / f"{sid}.txt").read_text(encoding="utf-8").strip()
        call_date = _call_date(sid)
        after = extract_entities(itn(raw), call_date, skus)
        before = extract_entities(raw, call_date, skus)
        hyps[sid] = {"text": normalize(raw, "bac").text,
                     "entities": {k: v[0] for k, v in _values(after).items()}}
        per[sid] = {"raw": raw, "after": _values(after), "before": _values(before),
                    "subset": "btc" if audio_set == "btc" else subset_of(sid, d["scenario_ref"].split()[0])}
    (run / "hypotheses.json").write_text(json.dumps(hyps, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    wer_cer = _wer_cer()
    report: dict = {"config": config, "canonicalization": CANON_RULE, "subsets": {}}
    for name in ("all", "select", "heldout", "hard", "btc"):
        ids = [s for s in dialogues if name == "all" or per[s]["subset"] == name]
        if not ids:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            g = {**gt, "dialogues": [{**dialogues[s], "full_text": canon(dialogues[s]["full_text"])} for s in ids]}
            h = {s: {**hyps[s], "text": canon(hyps[s]["text"])} for s in ids}
            Path(tmp, "ground_truth.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
            Path(tmp, "hypotheses.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")
            btc = wer_cer(tmp)
        # per key: [labelled values, found before ITN, found after ITN, extra values not in the labels]
        recall: dict[str, list[int]] = {}
        misses: dict[str, list[dict]] = {}
        for s in ids:
            gold = _values(dialogues[s]["entities"])
            for key in set(gold) | set(per[s]["after"]):
                vals, heard = gold.get(key, []), per[s]["after"].get(key, [])
                r = recall.setdefault(key, [0, 0, 0, 0])
                r[0] += len(vals)
                r[1] += sum(v in per[s]["before"].get(key, []) for v in vals)
                r[2] += sum(v in heard for v in vals)
                r[3] += sum(v not in vals for v in heard)
                for v in vals:
                    if v not in heard:
                        misses.setdefault(key, []).append({"session": s, "label": v, "heard": heard})
        audio = sum(timing[s]["audio_sec"] for s in ids)
        asr = sum(timing[s]["asr_sec"] for s in ids)
        per_file = sorted(timing[s]["asr_sec"] for s in ids)
        report["subsets"][name] = {
            "dialogues": len(ids), "audio_min": round(audio / 60, 1),
            "WER": btc["WER"], "CER": btc["CER"], "btc_entity_accuracy": btc["entity_accuracy"],
            "asr_sec": round(asr, 1), "asr_sec_per_audio_min": round(asr / (audio / 60), 1),
            "rtf": round(asr / audio, 3), "file_sec_p50": per_file[len(per_file) // 2],
            "file_sec_max": per_file[-1],
            "entity_recall": {k: {"n": v[0],
                                  "before_itn": round(100 * v[1] / v[0], 1) if v[0] else None,
                                  "after_itn": round(100 * v[2] / v[0], 1) if v[0] else None,
                                  "extra": v[3]} for k, v in sorted(recall.items())},
            "misses": {k: v[:8] for k, v in sorted(misses.items())},
        }

    subs: Counter = Counter()
    for s in dialogues:
        a, b = _words(canon(dialogues[s]["full_text"])), _words(canon(hyps[s]["text"]))
        for op, i1, i2, j1, j2 in SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
            if op == "replace" and i2 - i1 <= 3 and j2 - j1 <= 3:
                subs[(" ".join(a[i1:i2]), " ".join(b[j1:j2]))] += 1
    report["top_substitutions"] = [{"ref": r, "hyp": h, "count": c} for (r, h), c in subs.most_common(25)]
    (run / "score.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", nargs="+", required=True)
    ap.add_argument("--set", choices=sorted(SETS), default="team", help="btc = D01–D04 (data/asr_btc)")
    a = ap.parse_args()
    for config in a.config:
        r = score(config, a.set)
        for name, s in r["subsets"].items():
            rec = ", ".join(f"{k} {v['before_itn']}→{v['after_itn']}%" for k, v in s["entity_recall"].items()
                            if v["n"])
            print(f"{config:18s} {name:8s} n={s['dialogues']:2d} {s['audio_min']:5.1f}min WER {s['WER']:5.1f} "
                  f"CER {s['CER']:5.1f} BTC-ent {s['btc_entity_accuracy']:5.1f} "
                  f"{s['asr_sec_per_audio_min']:5.1f}s/min | {rec}")


if __name__ == "__main__":
    main()
