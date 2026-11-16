"""One command for generating journeys: generate → code gates → LLM judge → regenerate the failed ones (at most
`--retries` times) → what still fails goes to a human review list.

- Generator checks: a journey the generator could not finish (`GenerationError`, provider error), a session with no
  agent turn or an empty agent turn, and a tool result BTC's mock does not reproduce (`simulator/replay.py`) fail before
  any gate; old output of a failed journey never counts as passed.
- Plan check: each session's outcome follows its planned outcome (`PLAN_COMPATIBLE`).
- Code gates: `BLOCKING_GATES` of `simulator/quality_report.py` (call finished, customer not repeating, no budget
  dead end, no callback acted out in the same call).
- LLM judge: `simulator/judge.py` (BTC rubric + session goal); only `judge.BLOCKING` failures regenerate.
- Output: sessions in `data/dev` (or `--out-dir`), `logs/judge.jsonl` (one line per judged session, latest wins),
  `logs/review.json` (journeys still failing after the retries, with reasons).

    OPENAI_MODEL=gpt-5.4-mini OPENAI_TEMPERATURE=0.3 SIM_CUSTOMER_PROVIDER_SEQUENCE=openai,openai2 \\
    SIM_AGENT_PROVIDER_SEQUENCE=openai2,openai PYTHONPATH=.:BTC-Data-Vong1-TEAMS \\
    python -m simulator.generation.produce --journeys J018 --redo
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from config.env import load_env_file
from simulator.context_loader import load_agent_knowledge, resolve_source_root
from simulator.generation.batch_run import DEFAULT_OUT_DIR, run_batch
from simulator.judge import judge_session, load_rubric
from simulator.llm.registry import create_llm_client, create_role_llm_clients
from simulator.llm.types import LLMClient
from simulator.quality_report import build_report, load_plan, load_sessions
from simulator.order_rules import HANDOFF_CUES, customer_text
from simulator.replay import replay_failures

# A model reply that did not parse and was kept as words (S053, S137: a handoff brief read out as JSON).
JSON_SPOKEN_RX = re.compile(r'^\s*[{\[]|"(tool_calls|say|args|end_call)"\s*:')

JUDGE_FILE = "logs/judge.jsonl"
REVIEW_FILE = "logs/review.json"


def structure_failures(out_dir: Path, journeys: set[str]) -> dict[str, list[str]]:
    """journey → sessions the generator should never produce: no agent turn, or an agent turn without words
    (only the last turn may be tool-only, after the customer hung up)."""
    out: dict[str, list[str]] = {}
    for session in load_sessions(out_dir):
        if session["journey_id"] not in journeys:
            continue
        turns = session["turns"]
        agent = [t for t in turns if t["speaker"] == "A"]
        if not any(t.get("text") for t in agent):
            out.setdefault(session["journey_id"], []).append(f"structure {session['session_id']}: no agent turn")
        for i, t in enumerate(turns):
            if t["speaker"] == "A" and not t.get("text") and not (i == len(turns) - 1 and t.get("tool_calls")):
                out.setdefault(session["journey_id"], []).append(f"structure {t['turn_id']}: empty agent turn")
            if JSON_SPOKEN_RX.search(t.get("text") or ""):
                out.setdefault(session["journey_id"], []).append(f"structure {t['turn_id']}: JSON spoken as text")
    return out


# Planned session outcome -> session outcomes that still follow the plan. `chua_mua` is not a BTC outcome: the
# customer leaves without buying, with or without a callback. Planned buys whose product is out of stock on the call
# date (role_facts.planning_warnings) may also end without an order. `timeout` never follows a plan.
PLAN_COMPATIBLE: dict[str, frozenset[str]] = {
    "chot_don": frozenset({"chot_don"}),
    "hen_goi_lai": frozenset({"hen_goi_lai"}),
    "chua_mua": frozenset({"tu_choi", "hen_goi_lai"}),
    "tu_choi": frozenset({"tu_choi"}),
    "chuyen_may": frozenset({"chuyen_may"}),
    "doi_size": frozenset({"doi_size"}),
}
OUT_OF_STOCK_BUY = frozenset({"chot_don", "hen_goi_lai", "tu_choi"})


def allowed_outcomes(source_root: Path, plan: dict) -> frozenset[str]:
    """Session outcomes that follow the plan row `plan`."""
    from simulator.context_loader import build_simulation_context
    from simulator.role_facts import planning_warnings

    planned = plan["session_outcome"]
    if planned == "chot_don" and planning_warnings(plan, build_simulation_context(plan, source_root).role_facts):
        return OUT_OF_STOCK_BUY
    return PLAN_COMPATIBLE.get(planned, frozenset({planned}))


def plan_failures(source_root: Path, out_dir: Path, journeys: set[str]) -> dict[str, list[str]]:
    """journey → sessions whose outcome does not follow the planned one (PLAN_COMPATIBLE)."""
    from simulator.context_loader import read_customer_journey

    plans = {s["session_id"]: s for s in read_customer_journey(source_root)}
    out: dict[str, list[str]] = {}
    for session in load_sessions(out_dir):
        if session["journey_id"] not in journeys:
            continue
        plan = plans[session["session_id"]]
        # A health / child-safety question or a request for a person makes handoff the BTC answer (PB-06, HD-04) even
        # in a call planned to end with a callback (S007: "bố anh bị hô hấp, em có phải dược sĩ không?").
        cue = HANDOFF_CUES.search(customer_text(session["turns"]))
        if session["outcome"] == "chuyen_may" and plan["session_outcome"] == "hen_goi_lai" and cue:
            continue
        if session["outcome"] not in allowed_outcomes(source_root, plan):
            out.setdefault(session["journey_id"], []).append(
                f"off_plan {session['session_id']}: {session['outcome']} (planned {plan['session_outcome']})")
    return out


# The đề M1 hard cases (J051–J055): what the customer must say in that call for the case to exist. Each pattern must
# match the customer's turns (case-insensitive). J051 S121 once ended without the change of mind (2026-11-15).
HARD_CASE_CUES: dict[str, tuple[str, ...]] = {
    "S121": (r"\bbe\b", r"\b(size )?L\b"),             # đổi ý giữa chừng: màu be, rồi size L
    "S123": (r"\b12\s*m",),                            # thông tin mâu thuẫn: cuộc 1 nói 12m²
    "S124": (r"\b25\s*m",),                            # … cuộc 2 nói 25m²
    "S126": (r"500|giảm|khuyến mãi",),                 # đòi KM đã hết hạn (giảm 500 nghìn)
    "S127": (r"QCVN|kiểm nghiệm",),                    # hỏi điều không có trong tài liệu
    "S130": (r"20\s*%|giảm|khuyến mãi",),              # đòi KM đã hết hạn (giảm 20% trên Facebook)
}


def hard_case_failures(out_dir: Path, journeys: set[str]) -> dict[str, list[str]]:
    """journey → hard-case calls whose customer turns miss the case's cue (HARD_CASE_CUES)."""
    out: dict[str, list[str]] = {}
    for session in load_sessions(out_dir):
        cues = HARD_CASE_CUES.get(session["session_id"])
        if session["journey_id"] not in journeys or not cues:
            continue
        said = customer_text(session["turns"])
        missing = [c for c in cues if not re.search(c, said, re.I)]
        if missing:
            out.setdefault(session["journey_id"], []).append(f"hard_case {session['session_id']}: no cue {missing}")
    return out


# Gates that regenerate a journey: the call never finished, or the customer repeated itself. A test scenario keeps only
# the customer's turns and labels computed from the BTC mock (schemas/scenario_format.md), so agent-side gates
# (prices, totals, SKU spoken, list price…) are reported by quality_report but do not regenerate.
BLOCKING_GATES = ("timeout", "loop", "budget_dead_end", "callback_now")


def gate_failures(source_root: Path, out_dir: Path, journeys: set[str]) -> dict[str, list[str]]:
    """journey → blocking gate reasons (BLOCKING_GATES; `loop` only when the customer repeats), for `journeys` only."""
    report = build_report(source_root, out_dir)
    out: dict[str, list[str]] = {}
    for gate in BLOCKING_GATES:
        for v in report["violations"].get(gate, []):
            if gate == "loop" and "customer" not in v["reason"]:
                continue
            if v["journey_id"] in journeys:
                out.setdefault(v["journey_id"], []).append(f"{gate} {v['session_id']}: {v['reason']}")
    return out


def judge_failures(source_root: Path, out_dir: Path, journeys: set[str], judge: LLMClient) -> dict[str, list[str]]:
    """journey → blocking judge failures; every judged session is appended to logs/judge.jsonl."""
    rubric, plan, knowledge = load_rubric(source_root), load_plan(source_root), load_agent_knowledge(source_root)
    out: dict[str, list[str]] = {}
    log = out_dir / JUDGE_FILE
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as f:
        for session in load_sessions(out_dir):
            if session["journey_id"] not in journeys:
                continue
            result = judge_session(judge, rubric, session, plan.get(session["session_id"], {}), knowledge)
            result["judged_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            if result["blocking"]:
                out.setdefault(session["journey_id"], []).append(f"judge {session['session_id']}: {result['blocking']}")
    return out


def produce(source_root: Path, out_dir: Path, journeys: list[str], *, retries: int, redo: bool,
            pools: dict[str, list[LLMClient]], judge: LLMClient, seed: int = 0) -> dict:
    pending, rounds = list(journeys), []
    for attempt in range(retries + 1):
        manifest = run_batch(source_root, out_dir, pools, seed=seed, journey_ids=pending, redo=redo or attempt > 0)
        failed = {j: [f"generation_error: {e}"] for j, e in manifest.get("failed_journeys", {}).items()}
        checks = (structure_failures(out_dir, set(pending)), replay_failures(source_root, out_dir, set(pending)),
                  plan_failures(source_root, out_dir, set(pending)), hard_case_failures(out_dir, set(pending)),
                  gate_failures(source_root, out_dir, set(pending)))
        for check in checks:
            for journey, reasons in check.items():
                failed.setdefault(journey, []).extend(reasons)
        passed = set(pending) - set(failed)
        for journey, reasons in judge_failures(source_root, out_dir, passed, judge).items():
            failed.setdefault(journey, []).extend(reasons)
        rounds.append({"attempt": attempt, "journeys": pending, "failed": failed})
        pending = sorted(failed)
        if not pending:
            break
    review = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "journeys": {j: rounds[-1]["failed"][j] for j in pending}}
    (out_dir / REVIEW_FILE).write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"rounds": rounds, "review": review}


def main() -> None:
    load_env_file()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--journeys", required=True, help="e.g. J018,J046")
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--redo", action="store_true", help="regenerate even if the journeys already have output")
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--judge-provider", default="openai")
    a = ap.parse_args()
    source_root = resolve_source_root()
    out_dir = Path(a.out_dir) if a.out_dir else source_root / DEFAULT_OUT_DIR
    pools = {"customer": create_role_llm_clients("customer"), "agent": create_role_llm_clients("agent")}
    result = produce(source_root, out_dir, [j.strip() for j in a.journeys.split(",") if j.strip()],
                     retries=a.retries, redo=a.redo, pools=pools, judge=create_llm_client(a.judge_provider))
    for r in result["rounds"]:
        print(f"lần {r['attempt']}: {len(r['journeys'])} journey, trượt {sorted(r['failed'])}")
    print("cần duyệt tay:", result["review"]["journeys"] or "không")


if __name__ == "__main__":
    main()
