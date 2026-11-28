"""Run BTC's 7 public sample scenarios in both configs and score them: the dev loop of C.2 / C.4.

    .venv/bin/python eval/runners/run_samples.py eval/runs/<date> [--rag none] [--only SAMPLE-01,SAMPLE-05]
                                                                 [--config full|baseline_no_memory]
                                                                 [--scenarios <dir>]

Same runner as `run_eval.py` (`eval/runners/run_scenarios.py`); this just runs both configs into one folder
(`full.jsonl`, `baseline_no_memory.jsonl`, `run.log`) and calls `eval/runners/score.py` → `report.json`,
`report.md`. Needs DEEPSEEK_API_KEY and HARNESS_POSTGRES_URI in .env. RAG is on unless `--rag none`.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
os.chdir(REPO)
os.environ.setdefault("LANGSMITH_TRACING", "false")

from config.env import load_env_file  # noqa: E402

load_env_file()

from core.knowledge.retriever import RETRIEVERS  # noqa: E402
from core.llm.factory import build_observer  # noqa: E402
from eval.runners import score  # noqa: E402
from eval.runners.run_scenarios import CONFIGS, file_logger, load_scenarios, production_agents, run_all  # noqa: E402
from run_eval import make_retriever, rag_problem  # noqa: E402

SAMPLES = REPO / "BTC-Data-Vong1-TEAMS" / "test_set" / "public_sample"


async def amain(args: argparse.Namespace) -> int:
    args.out.mkdir(parents=True, exist_ok=True)
    log = file_logger(args.out / "run.log")
    only = set(filter(None, args.only.split(","))) or None
    scenarios = load_scenarios(args.scenarios, only)
    run_id = time.strftime("%Y%m%d-%H%M")
    log(f"== run_id={run_id} scenarios={len(scenarios)} from {args.scenarios} rag={args.rag} configs={args.configs}")
    retriever = make_retriever(args.rag, log)
    if problem := await rag_problem(retriever):
        log(f"!! RAG does not work ({args.rag}): {problem}")
        return 5
    make_agent = production_agents(retriever=retriever, observer=build_observer())
    c5 = None
    if args.c5_synthetic:
        from core.backoffice.improve import C5Pipeline
        c5 = await C5Pipeline.open(synthetic_authorized=True)
    try:
        for config in args.configs:
            await run_all(scenarios, config, args.out / f"{config}.jsonl", run_id, make_agent, log, c5=c5)
    finally:
        if c5:
            await c5.close()
    if set(args.configs) == set(CONFIGS):
        return score.main(["--scenarios", str(args.scenarios), "--full", str(args.out / "full.jsonl"),
                           "--baseline", str(args.out / "baseline_no_memory.jsonl"), "--out", str(args.out / "report.json")])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path, help="output folder, e.g. eval/runs/2026-11-10-public-sample")
    ap.add_argument("--scenarios", type=Path, default=SAMPLES)
    ap.add_argument("--rag", choices=[*sorted(RETRIEVERS), "none"], default="sparse_colbert")
    ap.add_argument("--only", default="")
    ap.add_argument("--config", dest="configs", action="append", choices=CONFIGS, default=None,
                    help="run one config only (default: both)")
    ap.add_argument("--c5-synthetic", action="store_true",
                    help="authorize C5 processing and model transmission of synthetic-only calls")
    args = ap.parse_args()
    args.configs = args.configs or list(CONFIGS)
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
