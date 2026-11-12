"""Check core.loop.normalize.normalize_text on both input channels, against the version on origin/main.

    PYTHONPATH=.:BTC-Data-Vong1-TEAMS HARNESS_NORMALIZATION_MODEL=on \
        python -m eval.runners.normalize_check --asr-configs core-fasterwhisper-small core-phowhisper-small-v2

- chat: every customer turn of eval/testsets/{test_v1,dev} (clean and chat_teencode). Entities already in the
  raw text must survive; entities gained; turns changed; seq2seq model runs; latency per turn.
- asr: BTC public samples with customer_turns_asr (entities of the ASR version vs the clean version), and the
  team ASR set (raw transcripts in data/asr_team/runs/<config>/) against ground_truth.json entities.
Writes data/asr_team/runs/normalize_check.json and prints a summary.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
import types
from collections import Counter
from pathlib import Path

from core.loop.normalize import normalize_text as new_normalize
from core.speech.entities import extract_entities
from simulator.audio.ground_truth import ASR_DIR, DEV_DIR, sku_by_term

ROOT = Path(__file__).resolve().parents[2]


def old_normalize():
    """normalize_text as it is on origin/main (C2 rules only), loaded from git without touching the tree."""
    src = subprocess.run(["git", "show", "origin/main:core/loop/normalize.py"], cwd=ROOT, check=True,
                         capture_output=True, text=True).stdout
    mod = types.ModuleType("old_normalize")
    exec(compile(src, "old_normalize.py", "exec"), mod.__dict__)
    return mod.normalize_text


def _values(ents: dict) -> dict[str, list]:
    return {k: (v if isinstance(v, list) else [v]) for k, v in ents.items()}


def _flat(ents: dict) -> set[tuple[str, str]]:
    return {(k, str(x)) for k, v in _values(ents).items() for x in v}


def chat_turns():
    for split in ("test_v1", "dev"):
        for f in sorted((ROOT / "eval" / "testsets" / split).glob("J*.json")):
            scn = json.loads(f.read_text(encoding="utf-8"))
            for call_name, call in scn["calls"].items():
                mode = call.get("input_mode", "clean")
                for t in call.get("customer_turns_asr") or call.get("customer_turns", []):
                    yield split, f"{f.stem}/{call_name}", mode, t


def check_chat(old, skus) -> dict:
    stats: Counter = Counter()
    lost, gained, examples, latency = [], Counter(), [], []
    for split, where, mode, raw in chat_turns():
        t0 = time.perf_counter()
        new = new_normalize(raw)
        latency.append((time.perf_counter() - t0) * 1000)
        prev = old(raw)
        stats[f"turns_{mode}"] += 1
        stats["changed_new"] += new != raw
        stats["changed_old"] += prev != raw
        stats["differs_from_old"] += new != prev
        e_raw, e_new = _flat(extract_entities(raw, "2026-10-15", skus)), _flat(extract_entities(new, "2026-10-15", skus))
        for k, v in e_raw - e_new:
            lost.append({"where": where, "key": k, "value": v, "raw": raw, "new": new})
        for k, _ in e_new - e_raw:
            gained[k] += 1
        if new != prev and len(examples) < 25:
            examples.append({"where": where, "mode": mode, "raw": raw, "old": prev, "new": new})
    latency.sort()
    return {"stats": dict(stats), "entities_lost": lost, "entities_gained": dict(gained),
            "latency_ms": {"mean": round(sum(latency) / len(latency), 2), "p95": round(latency[int(len(latency) * .95)], 2),
                           "max": round(latency[-1], 1)}, "examples": examples}


def _turns_with_asr(node):
    if isinstance(node, dict):
        if node.get("customer_turns_asr") and node.get("customer_turns"):
            yield node
        for v in node.values():
            yield from _turns_with_asr(v)
    elif isinstance(node, list):
        for v in node:
            yield from _turns_with_asr(v)


def check_public_asr(old, skus) -> list[dict]:
    rows = []
    for f in sorted((ROOT / "BTC-Data-Vong1-TEAMS" / "test_set" / "public_sample").glob("*.json")):
        for call in _turns_with_asr(json.loads(f.read_text(encoding="utf-8"))):
            for clean, asr in zip(call["customer_turns"], call["customer_turns_asr"]):
                want = _flat(extract_entities(new_normalize(clean), "2026-10-15", skus))
                rows.append({"sample": f.stem, "clean": clean, "asr": asr, "old": old(asr), "new": new_normalize(asr),
                             "entities_clean": sorted(want),
                             "entities_asr_old": sorted(_flat(extract_entities(old(asr), "2026-10-15", skus))),
                             "entities_asr_new": sorted(_flat(extract_entities(new_normalize(asr), "2026-10-15", skus)))})
    return rows


def check_team_asr(configs: list[str], old, skus) -> dict:
    gt = {d["id"]: d for d in json.loads((ASR_DIR / "ground_truth.json").read_text(encoding="utf-8"))["dialogues"]}
    out = {}
    for config in configs:
        run = ASR_DIR / "runs" / config
        per_key: dict[str, list[int]] = {}
        for sid, d in gt.items():
            path = run / f"{sid}.txt"
            if not path.exists():
                continue
            raw = path.read_text(encoding="utf-8")
            call_date = json.loads(next(DEV_DIR.glob(f"*/{sid}.json")).read_text(encoding="utf-8"))["call_date"]
            got_new = _values(extract_entities(new_normalize(raw), call_date, skus))
            got_old = _values(extract_entities(old(raw), call_date, skus))
            for key, vals in _values(d["entities"]).items():
                r = per_key.setdefault(key, [0, 0, 0])
                r[0] += len(vals)
                r[1] += sum(v in got_old.get(key, []) for v in vals)
                r[2] += sum(v in got_new.get(key, []) for v in vals)
        total = [sum(v[i] for v in per_key.values()) for i in range(3)]
        out[config] = {"per_key": {k: {"n": v[0], "old": round(100 * v[1] / v[0], 1), "new": round(100 * v[2] / v[0], 1)}
                                   for k, v in sorted(per_key.items())},
                       "total": {"n": total[0], "old": round(100 * total[1] / total[0], 1),
                                 "new": round(100 * total[2] / total[0], 1)}}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--asr-configs", nargs="*", default=[])
    a = ap.parse_args()
    old, skus = old_normalize(), sku_by_term()
    report = {"chat": check_chat(old, skus), "public_asr": check_public_asr(old, skus),
              "team_asr": check_team_asr(a.asr_configs, old, skus)}
    path = ASR_DIR / "runs" / "normalize_check.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    c = report["chat"]
    print("chat:", c["stats"], "lost", len(c["entities_lost"]), "gained", c["entities_gained"], "latency", c["latency_ms"])
    for r in report["public_asr"]:
        print("public asr:", r["sample"], "| clean", r["entities_clean"], "| old", r["entities_asr_old"],
              "| new", r["entities_asr_new"])
    for config, r in report["team_asr"].items():
        print("team asr:", config, r["total"], {k: (v["old"], v["new"]) for k, v in r["per_key"].items()})
    print("wrote", path.relative_to(ROOT))


if __name__ == "__main__":
    main()
