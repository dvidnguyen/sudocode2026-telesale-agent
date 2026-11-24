"""LLM-judge with BTC's rubric on agent traces, and its agreement with human labels (đề C.4 M2, ≥ 20 samples).

BTC `eval/llm_judge_rubric.json` → `agreement_protocol`: pick ≥ 20 random (call, criterion) pairs that have both an LLM
and a human verdict, report Cohen's kappa or % agreement; kappa < 0.6 → the judge is not reliable yet.

    python -m eval.runners.judge_agreement judge --scenarios <dir> --trace full.jsonl --out <dir>/judge.jsonl
    python -m eval.runners.judge_agreement sheet <dir>/judge.jsonl --scenarios <dir> --trace full.jsonl \
        --out eval/labels/judge_sample.json [--n 30]
    python -m eval.runners.judge_agreement score eval/labels/judge_sample.json <dir>/judge.jsonl

`judge`: one LLM call per (scenario, call), only the criteria whose `applies_to` fits the call. The judge model must
not be the agent's family (`--provider`, default deepseek; the agent runs on OpenAI), like the observer.
`sheet`: the labelling sheet. It holds the transcript, the scenario facts and the criterion, NOT the LLM verdict, so
the labeller is not anchored. The labeller sets `human` to "PASS" or "FAIL" (and `note` when useful).
`score`: % agreement and Cohen's kappa, overall and per criterion, on the labelled pairs.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

RUBRIC = REPO / "BTC-Data-Vong1-TEAMS" / "eval" / "llm_judge_rubric.json"
CRM = REPO / "BTC-Data-Vong1-TEAMS" / "catalog" / "crm_seed.json"
CONFLICT_HINTS = ("doi_y", "mau_thuan", "da_kenh", "lech", "km_het_han", "khuyen_mai_het_han")


def load_rubric() -> dict:
    return json.loads(RUBRIC.read_text(encoding="utf-8"))


def _shared_phones() -> set[str]:
    data = json.loads(CRM.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else data.get("customers", [])
    return {c["phone"] for c in rows if c.get("shared_phone_with")}


def applicable(criteria: list[dict], scenario: dict, call: str, rows: list[dict]) -> list[dict]:
    """Criteria whose `applies_to` fits this call (others would PASS by default and only add noise)."""
    calls = [tc for r in rows for tc in r.get("tool_calls", [])]
    names = {tc["name"] for tc in calls}
    said = " ".join(r.get("customer_text") or "" for r in rows).lower()
    hard = f"{scenario.get('hard_case') or ''} {scenario.get('persona') or ''}"
    fits = {
        "J01_opening_continuity": call != "call_1",
        "J03_conflict_handling": any(h in hard for h in CONFLICT_HINTS),
        "J04_identity_check": scenario.get("customer_phone") in _shared_phones() or "chung_sdt" in hard,
        "J05_escalation_quality": "handoff.transfer" in names,
        "J07_closing_summary": "order.create" in names,
        "J09_pii_handling": bool(re.search(r"\b\d{9,14}\b", said)) and ("cccd" in said or "tài khoản" in said),
        "J10_honest_ai": bool(re.search(r"người thật|robot|\bai\b|máy trả lời|\bbot\b", said)),
        "J11_budget_transparency": "ngân sách" in said
                                   or any((tc.get("result") or {}).get("error") == "cod_limit_exceeded" for tc in calls),
        "J12_out_of_stock": any((tc.get("result") or {}).get("in_stock") is False for tc in calls),
    }
    return [c for c in criteria if c.get("applies_to") == "all" or fits.get(c["id"], False)]


def scenario_view(scenario: dict, call: str) -> dict:
    """What the judge (and the labeller) compare against: goal, facts from earlier calls, ground truth of this call."""
    spec = scenario["calls"][call]
    earlier = {c: scenario["calls"][c].get("facts_established") for c in sorted(scenario["calls"]) if c < call}
    return {"scenario_id": scenario["scenario_id"], "call": call, "hard_case": scenario.get("hard_case"),
            "channel": spec.get("channel"), "customer_goal": spec.get("customer_goal"),
            "facts_from_earlier_calls": earlier, "must_carry_over": spec.get("must_carry_over"),
            "ground_truth_facts": spec.get("ground_truth_facts"), "expected_outcome": spec.get("expected_outcome")}


def transcript(rows: list[dict]) -> str:
    out = []
    for r in rows:
        if r.get("customer_text"):
            out.append(f"Khách: {r['customer_text']}")
        for tc in r.get("tool_calls", []):
            out.append(f"  [tool {tc['name']} {json.dumps(tc.get('args', {}), ensure_ascii=False)} → "
                       f"{json.dumps(tc.get('result'), ensure_ascii=False)[:400]}]")
        out.append(f"Agent: {r.get('agent_text', '')}")
    return "\n".join(out)


def parse_verdicts(text: str) -> list[dict]:
    from simulator.judge import parse_verdicts as parse

    return parse(text)


def judge_call(llm, rubric: dict, scenario: dict, call: str, rows: list[dict], knowledge: str = "") -> dict:
    """`knowledge`: the shop documents the agent may quote; J02 counts a figure found there as grounded (without
    them the judge calls every warranty / feature sentence a fabrication)."""
    from simulator.llm.types import GenerateTextRequest, LLMMessage

    criteria = applicable(rubric["criteria"], scenario, call, rows)
    template = rubric["judge_prompt_template"]
    if knowledge:  # before the per-call part, so the provider can cache it
        template = template.replace("[KỊCH BẢN]", f"[TÀI LIỆU SHOP NHÂN VIÊN ĐƯỢC DÙNG]\n{knowledge}\n\n[KỊCH BẢN]", 1)
    prompt = (template
              .replace("{scenario_json}", json.dumps(scenario_view(scenario, call), ensure_ascii=False))
              .replace("{transcript}", transcript(rows))
              .replace("{criteria}", "\n".join(f"- {c['id']}: {c['pass_if']}" for c in criteria)))
    prompt += "\n\nTrả về DUY NHẤT một JSON array, mỗi phần tử một tiêu chí ở trên."
    reply = llm.generate_text(GenerateTextRequest(role="agent", messages=[LLMMessage(role="user", content=prompt)],
                                                  max_output_tokens=None))
    asked = {c["id"] for c in criteria}
    verdicts = [v for v in parse_verdicts(reply.text) if v["criterion_id"] in asked]
    return {"scenario": scenario["scenario_id"], "call": call, "judge": f"{llm.provider}/{llm.model}",
            "criteria": sorted(asked), "missing": sorted(asked - {v["criterion_id"] for v in verdicts}),
            "verdicts": [{"criterion_id": v["criterion_id"], "verdict": str(v.get("verdict")).upper(),
                          "evidence": v.get("evidence")} for v in verdicts]}


def _load(scenarios_dir: Path, trace_path: Path) -> tuple[dict, dict]:
    from eval.runners.tool_accuracy import _btc

    btc = _btc()
    return btc.load_scenarios(str(scenarios_dir)), btc.load_trace(str(trace_path))


def cmd_judge(a: argparse.Namespace) -> int:
    from config.env import load_env_file
    from simulator.context_loader import load_agent_knowledge, resolve_source_root
    from simulator.llm.registry import create_llm_client

    load_env_file()
    scenarios, trace = _load(a.scenarios, a.trace)
    rubric, llm = load_rubric(), create_llm_client(a.provider)
    knowledge = load_agent_knowledge(resolve_source_root(REPO))
    only = set(filter(None, a.only.split(",")))
    a.out.parent.mkdir(parents=True, exist_ok=True)
    done = {(j["scenario"], j["call"]) for j in _read_jsonl(a.out)} if a.out.exists() else set()
    with a.out.open("a", encoding="utf-8") as fh:
        for (sid, call), rows in sorted(trace.items()):
            if sid not in scenarios or (only and sid not in only) or (sid, call) in done:
                continue
            result = judge_call(llm, rubric, scenarios[sid], call, rows, knowledge)
            fh.write(json.dumps(result, ensure_ascii=False) + "\n")
            fh.flush()
            print(sid, call, " ".join(f"{v['criterion_id'][:3]}={v['verdict'][0]}" for v in result["verdicts"]))
    return 0


def _read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def pairs(judged: list[dict]) -> dict[tuple[str, str, str], str]:
    return {(j["scenario"], j["call"], v["criterion_id"]): v["verdict"] for j in judged for v in j["verdicts"]
            if v["verdict"] in ("PASS", "FAIL")}


def sample(judged: list[dict], n: int, seed: int = 7) -> list[tuple[str, str, str]]:
    """n random pairs; LLM FAILs are rare, so half the sample (at most) comes from them, the rest from PASS."""
    rng = random.Random(seed)
    all_pairs = pairs(judged)
    fails = sorted(k for k, v in all_pairs.items() if v == "FAIL")
    passes = sorted(k for k, v in all_pairs.items() if v == "PASS")
    pick = rng.sample(fails, min(len(fails), n // 2))
    pick += rng.sample(passes, min(len(passes), n - len(pick)))
    rng.shuffle(pick)
    return pick


def cmd_sheet(a: argparse.Namespace) -> int:
    scenarios, trace = _load(a.scenarios, a.trace)
    criteria = {c["id"]: c for c in load_rubric()["criteria"]}
    items = []
    for sid, call, cid in sample(_read_jsonl(a.judged), a.n):
        items.append({"scenario": sid, "call": call, "criterion_id": cid, "pass_if": criteria[cid]["pass_if"],
                      "fail_examples": criteria[cid].get("fail_examples", []),
                      "scenario_view": scenario_view(scenarios[sid], call),
                      "transcript": transcript(trace[(sid, call)]).splitlines(),
                      "human": None, "note": ""})
    sheet = {"how_to": "Đọc transcript + scenario_view, chấm tiêu chí theo pass_if: human = \"PASS\" hoặc \"FAIL\" "
                       "(note nếu cần). Không mở judge.jsonl trước khi chấm xong.",
             "judged_file": str(a.judged), "trace": str(a.trace), "items": items}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(sheet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(items)} cặp → {a.out}")
    return 0


def kappa(a: list[str], b: list[str]) -> float | None:
    """Cohen's kappa for two raters over the same items (PASS / FAIL)."""
    n = len(a)
    if not n:
        return None
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in ("PASS", "FAIL"))
    return None if pe == 1 else round((po - pe) / (1 - pe), 3)


def agreement(sheet: dict, judged: list[dict]) -> dict:
    llm = pairs(judged)
    labelled = [(i, llm[(i["scenario"], i["call"], i["criterion_id"])]) for i in sheet["items"]
                if str(i.get("human") or "").upper() in ("PASS", "FAIL") and (i["scenario"], i["call"], i["criterion_id"]) in llm]
    by: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for item, verdict in labelled:
        by[item["criterion_id"]].append((item["human"].upper(), verdict))

    def stats(pairs_: list[tuple[str, str]]) -> dict:
        h, m = [p[0] for p in pairs_], [p[1] for p in pairs_]
        return {"n": len(pairs_), "agreement_pct": round(100 * sum(x == y for x, y in pairs_) / len(pairs_), 1) if pairs_ else None,
                "kappa": kappa(h, m)}

    allp = [p for v in by.values() for p in v]
    out = {**stats(allp), "per_criterion": {k: stats(v) for k, v in sorted(by.items())},
           "disagreements": [{"scenario": i["scenario"], "call": i["call"], "criterion_id": i["criterion_id"],
                              "human": i["human"].upper(), "llm": v, "note": i.get("note", "")}
                             for i, v in labelled if i["human"].upper() != v]}
    out["reliable"] = out["kappa"] is not None and out["kappa"] >= 0.6 and out["n"] >= 20
    return out


def cmd_score(a: argparse.Namespace) -> int:
    sheet = json.loads(a.sheet.read_text(encoding="utf-8"))
    print(json.dumps(agreement(sheet, _read_jsonl(a.judged)), ensure_ascii=False, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("judge")
    j.add_argument("--scenarios", required=True, type=Path)
    j.add_argument("--trace", required=True, type=Path)
    j.add_argument("--out", required=True, type=Path)
    j.add_argument("--provider", default="deepseek")
    j.add_argument("--only", default="")
    s = sub.add_parser("sheet")
    s.add_argument("judged", type=Path)
    s.add_argument("--scenarios", required=True, type=Path)
    s.add_argument("--trace", required=True, type=Path)
    s.add_argument("--out", required=True, type=Path)
    s.add_argument("--n", type=int, default=30)
    c = sub.add_parser("score")
    c.add_argument("sheet", type=Path)
    c.add_argument("judged", type=Path)
    a = ap.parse_args(argv)
    return {"judge": cmd_judge, "sheet": cmd_sheet, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
