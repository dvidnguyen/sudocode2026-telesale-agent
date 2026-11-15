"""Summarise a shadow run of the Jev checkpoints from a dev-set trace (eval/runners/run_scenarios.py output).

    .venv/bin/python eval/runners/judge_shadow_report.py eval/runs/<run>/full.jsonl [--rerun rerun.json] [--labels labels.json]

Prints markdown: coverage and latency of `_judge` (verify) and `_judge_tool` (approve), findings per question,
refused tool calls, and, with `--labels` (eval/judge/shadow_labels_*.json), precision of each finding at the
YES threshold plus agreement on the approve decisions. `--rerun` replaces the trace's judge results by a later
re-ask of the saved states ({"verify": {"<sid>/<call>/T<n>": result}, "approve": {"<sid>/<call>/T<n>/<i>": result}}).
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from pathlib import Path


def key_of(row: dict) -> str:
    return f"{row['scenario_id']}/{row['call']}/T{row['turn']}"


def pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f} % ({n}/{d})" if d else "–"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trace", type=Path)
    ap.add_argument("--rerun", type=Path, default=None)
    ap.add_argument("--labels", type=Path, default=None)
    args = ap.parse_args()
    rows = [json.loads(line) for line in args.trace.read_text(encoding="utf-8").splitlines() if line.strip()]
    rerun = json.loads(args.rerun.read_text(encoding="utf-8")) if args.rerun else {"verify": {}, "approve": {}}
    labels = json.loads(args.labels.read_text(encoding="utf-8")) if args.labels else None

    verify = {key_of(r): rerun["verify"].get(key_of(r)) or r.get("_judge") for r in rows if r.get("_judge")}
    approve = {}
    for r in rows:
        for i, e in enumerate(r.get("_judge_tool") or []):
            k = f"{key_of(r)}/{i}"
            approve[k] = rerun["approve"].get(k) or e
    judged = [v for v in verify.values() if v and not v.get("error")]
    ms = sorted(v["ms"] for v in judged if "ms" in v)
    print(f"# Jev shadow — {args.trace}\n")
    print(f"- Lượt: {len(rows)} · verify chấm được: {len(judged)} · lỗi API: {sum(1 for v in verify.values() if v.get('error'))}")
    if ms:
        print(f"- Verify ms: trung vị {statistics.median(ms):.0f} · p95 {ms[int(0.95 * (len(ms) - 1))]} · max {ms[-1]}")
    version = next((v.get("version") for v in judged), None)
    print(f"- Questions version: {version}\n")
    findings, unsettled = Counter(), Counter()
    for v in judged:
        findings.update(v["decision"]["findings"])
        unsettled.update(v["decision"]["unsettled"])
    print("## Verify: finding theo câu hỏi\n\n| Finding | Lượt |\n|---|---|")
    for k, n in findings.most_common():
        print(f"| {k} | {n} |")
    print(f"| (lượt có ≥ 1 finding) | {sum(1 for v in judged if v['decision']['findings'])} |")
    print("\nChưa rõ (0.3–0.7): " + ", ".join(f"{k} {n}" for k, n in unsettled.most_common()) + "\n")
    ams = sorted(e["ms"] for e in approve.values() if "ms" in e)
    tools = Counter(e["tool"] for e in approve.values())
    print(f"## Approve: {len(approve)} tool call ({', '.join(f'{t} {n}' for t, n in tools.items())}) · lỗi API {sum(1 for e in approve.values() if e.get('error'))}")
    if ams:
        print(f"ms trung vị {statistics.median(ams):.0f} · p95 {ams[int(0.95 * (len(ams) - 1))]}\n")
    print("| Tool call | Tool | Xác suất | Quyết định |\n|---|---|---|---|")
    for k, e in approve.items():
        d = e.get("decision") or {}
        if e.get("error") or not d.get("approved", True) or e["tool"] == "handoff__transfer":
            probs = " ".join(f"{q}={p:.2f}" for q, p in (e.get("answers") or {}).items() if isinstance(p, (int, float)))
            print(f"| {k} | {e['tool']} | {probs or e.get('error')} | {'approved' if d.get('approved') else 'refused'} |")
    if not labels:
        return 0
    print("\n## So với nhãn tay\n")
    lv = labels.get("verify", {})
    per = {}
    for k, v in verify.items():
        lab = lv.get(k)
        if lab is None or not v or v.get("error"):
            continue
        for f in v["decision"]["findings"]:
            ok = (lab != "clean") and bool(lab.get(f))
            per.setdefault(f, [0, 0])
            per[f][0] += ok
            per[f][1] += 1
    print("| Finding (≥ YES) | Đúng theo nhãn |\n|---|---|")
    for f, (ok, n) in sorted(per.items()):
        print(f"| {f} | {pct(ok, n)} |")
    total_ok, total = sum(v[0] for v in per.values()), sum(v[1] for v in per.values())
    print(f"| tất cả | {pct(total_ok, total)} |")
    clean = [k for k, lab in lv.items() if lab == "clean" and k in verify]
    missed = [k for k in clean if verify[k].get("decision", {}).get("findings")]
    print(f"\nLượt sạch theo nhãn: {len(clean)}, Jev cờ nhầm: {len(missed)} {missed or ''}")
    la = labels.get("approve", {})
    agree, n = 0, 0
    for k, e in approve.items():
        want = la.get(k) or la.get(f"_default_{e['tool']}")
        if not want or e.get("error"):
            continue
        got = "approved" if e["decision"]["approved"] else "refused"
        agree += got == want
        n += 1
    print(f"Approve trùng nhãn: {pct(agree, n)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
