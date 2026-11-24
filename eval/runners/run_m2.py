"""M2: run BTC-format scenarios with the customer simulator (`simulator/m2/customer.py`) against the agent, for several
seeds, and report TSR mean ± standard deviation (BTC `simulator/customer_simulator_spec.md` §4–5).

    PYTHONPATH=. python -m eval.runners.run_m2 --scenarios eval/testsets/private_v2 \\
        --only J051,J052 --seeds 0 1 2 --out eval/runs/2026-11-15-m2

Per seed: `trace_seed<k>.jsonl` (BTC trace format, scored by `reference_eval.py`) and `simulator_log_seed<k>.jsonl`
(one line per call, spec §4). `report.json`: TSR of each seed, mean, standard deviation, max − min (BTC checks
≤ 10 points on 5 scenarios × 3 seeds), and per scenario which seeds passed.
"""
from __future__ import annotations

import argparse
import asyncio
import importlib.util
import json
import statistics
import sys
import time
from collections import defaultdict
from dataclasses import asdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BTC = REPO / "BTC-Data-Vong1-TEAMS"
sys.path[:0] = [str(REPO), str(BTC)]

from eval.runners.run_scenarios import file_logger, load_scenarios, production_agents, run_all  # noqa: E402
from simulator.m2.customer import SimCustomer, load_names, load_personas  # noqa: E402

TOOL_OUTCOMES = (("handoff.transfer", "ticket_id", "chuyen_may"), ("order.create", "order_id", "chot_don"),
                 ("schedule.callback", "callback_id", "hen_goi_lai"))


def reference_eval():
    spec = importlib.util.spec_from_file_location("btc_reference_eval", BTC / "eval" / "reference_eval.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    return module


class Customers:
    """`customer` factory for `run_scenario`: one `SimCustomer` per call, all kept for the §4 log."""

    def __init__(self, personas: dict, llm, judge, seed: int, check_call):
        self.personas, self.llm, self.judge, self.seed, self.check_call = personas, llm, judge, seed, check_call
        self.names = load_names(BTC)
        self.sims: list[SimCustomer] = []

    def __call__(self, scn: dict, call_name: str, call: dict) -> SimCustomer:
        sim = SimCustomer(scn, call_name, call, self.personas[scn["persona"]], self.llm, self.judge, self.seed,
                          self.check_call, self.names)
        self.sims.append(sim)
        return sim


def call_outcome(rows: list[dict]) -> str | None:
    """The call's outcome from the agent's successful closing tool, if any."""
    calls = [c for r in rows for c in r.get("tool_calls") or []]
    for name, key, outcome in TOOL_OUTCOMES:
        if any(c.get("name") == name and key in (c.get("result") or {}) for c in calls):
            return outcome
    return None


def logs_of(customers: Customers, rows: list[dict]) -> list[dict]:
    """Spec §4 lines; a call the customer did not end by patience / timeout takes the outcome of the agent's tool."""
    by_call = defaultdict(list)
    for r in rows:
        by_call[(r["scenario_id"], r["call"])].append(r)
    out = []
    for sim in customers.sims:
        log = asdict(sim.log)
        if log["outcome"] is None:
            log["outcome"] = call_outcome(by_call[(log["scenario_id"], log["call"])]) or "khac"
        out.append(log)
    return out


def summary(tsr_by_seed: dict[int, dict]) -> dict:
    values = [r["value"] for r in tsr_by_seed.values() if r.get("value") is not None]
    return {"tsr_by_seed": {k: r["value"] for k, r in tsr_by_seed.items()},
            "mean": round(statistics.mean(values), 1) if values else None,
            "stdev": round(statistics.pstdev(values), 1) if len(values) > 1 else 0.0,
            "spread": round(max(values) - min(values), 1) if values else None}


async def run(scenarios: list[dict], seeds: list[int], out: Path, make_agent, llm, judge, log, config: str = "full",
              parallel: int = 1) -> dict:
    ref, personas = reference_eval(), load_personas(BTC)
    out.mkdir(parents=True, exist_ok=True)
    tsr, per_scenario = {}, defaultdict(dict)
    by_id = {s["scenario_id"]: s for s in scenarios}
    for seed in seeds:
        customers = Customers(personas, llm, judge, seed, ref.check_call)
        run_id = f"m2-seed{seed}-{int(time.time())}"
        rows = await run_all(scenarios, config, out / f"trace_seed{seed}.jsonl", run_id, make_agent, log,
                             parallel=parallel, customer=customers)
        lines = logs_of(customers, rows)
        (out / f"simulator_log_seed{seed}.jsonl").write_text(
            "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")
        grouped = defaultdict(list)
        for r in rows:
            grouped[(r["scenario_id"], r["call"])].append(r)
        for k in grouped:
            grouped[k].sort(key=lambda r: r["turn"])
        tsr[seed] = ref.task_success_rate(by_id, grouped)
        failed = {f["scenario"] for f in tsr[seed]["failures"]}
        for sid in by_id:
            per_scenario[sid][seed] = sid not in failed
        log(f"== seed {seed}: TSR {tsr[seed]['value']} ({tsr[seed]['passed']}/{tsr[seed]['total']})")
    report = {**summary(tsr), "per_scenario": per_scenario, "scenarios": len(scenarios), "seeds": seeds,
              "hard_cases_by_seed": {k: (r.get("hard_cases") or {}).get("value") for k, r in tsr.items()}}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    from config.env import load_env_file
    from simulator.llm.registry import create_llm_client

    load_env_file()
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scenarios", type=Path, required=True)
    ap.add_argument("--only", default="", help="scenario ids, comma separated")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--provider", default="openai", help="LLM provider of the customer and of its classifier")
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--config", choices=("full", "baseline_no_memory"), default="full",
                    help="baseline_no_memory: the agent re-asks, so patience drops (spec R1)")
    a = ap.parse_args(argv)
    only = {x.strip() for x in a.only.split(",") if x.strip()} or None
    scenarios = load_scenarios(a.scenarios, only)
    a.out.mkdir(parents=True, exist_ok=True)
    log = file_logger(a.out / "run.log")
    llm = judge = create_llm_client(a.provider)
    report = asyncio.run(run(scenarios, a.seeds, a.out, production_agents(), llm, judge, log, config=a.config,
                             parallel=a.parallel))
    print(json.dumps({k: report[k] for k in ("tsr_by_seed", "mean", "stdev", "spread")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
