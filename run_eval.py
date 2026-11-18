"""Entry point BTC runs for cross-grading (`BTC-Data-Vong1-TEAMS/README.md`, "Quy trình chấm chéo"):

    python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl

Runs every scenario of `<dir>` through the real harness (`CallAgent`: DeepSeek, the two MCP servers,
Postgres for memory) and writes one trace line per agent turn in `schemas/trace_log.schema.json` format.
Score with BTC's script:

    python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios <dir> --trace full.jsonl --baseline baseline.jsonl

or `python -m eval.runners.score` (same numbers + the A.6 table as markdown). Needs `.env` with
`DEEPSEEK_API_KEY` and `HARNESS_POSTGRES_URI` (`docker compose up -d --wait`).
Policy RAG is on when Qdrant + index are available (`docs/architecture/rag.md`); `--rag none` turns it off.
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
os.chdir(REPO)
os.environ.setdefault("LANGSMITH_TRACING", "false")  # no prompts to a SaaS while grading

from config.env import load_env_file  # noqa: E402

load_env_file()

from core.loop.knowledge import RETRIEVERS, QdrantRetriever  # noqa: E402
from core.mcp.servers import rag_via  # noqa: E402
from config.env import required_env  # noqa: E402
from core.loop.llm import model_label  # noqa: E402
from core.loop.llm import build_model  # noqa: E402
from eval.runners.run_scenarios import CONFIGS, file_logger, load_scenarios, production_agents, run_all  # noqa: E402


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Run BTC scenarios through the harness and write the trace JSONL.")
    ap.add_argument("--scenarios", required=True, type=Path, help="folder of scenario .json files")
    ap.add_argument("--config", required=True, choices=CONFIGS)
    ap.add_argument("--out", required=True, type=Path, help="trace JSONL to write")
    ap.add_argument("--rag", choices=[*sorted(RETRIEVERS), "none"], default="sparse_colbert",
                    help="policy RAG variant (needs Qdrant + index); none = off")
    ap.add_argument("--only", default="", help="comma-separated scenario_ids to run")
    ap.add_argument("--run-id", default="", help="run_id in the trace (default: timestamp)")
    ap.add_argument("--log", type=Path, default=None, help="append the run log here (default: <out>.log)")
    ap.add_argument("--no-closing-turn", action="store_true",
                    help="skip the extra agent turn after the last customer turn (BTC 11/2026 adds it)")
    ap.add_argument("--parallel", type=int, default=1, help="scenarios run at a time (latency figures: use 1)")
    ap.add_argument("--c5-synthetic", action="store_true",
                    help="authorize C5 processing and model transmission of synthetic-only calls")
    ap.add_argument("--c5-feedback-out", type=Path,
                    help="new protected synthetic feedback handoff file (requires C5)")
    args = ap.parse_args(argv)
    if args.c5_feedback_out and not args.c5_synthetic:
        ap.error("--c5-feedback-out requires --c5-synthetic")
    return args


def make_retriever(name: str, log):
    """Policy retriever for the whole run. `HARNESS_RAG_VIA=mcp`: a proxy to ONE `mcp-knowledge` server shared by all
    scenarios (the per-scenario MCP servers are catalog + memory only), closed at exit."""
    if name == "none":
        return None
    if rag_via() == "mcp":
        import atexit

        from core.mcp.client import MCPClient
        from core.mcp.proxies import KnowledgeProxy
        from core.mcp.servers import knowledge_server, tool_timeout_s

        client = MCPClient({"knowledge": knowledge_server()}, timeout_s=tool_timeout_s()).start()
        atexit.register(client.close)
        log(f"RAG via mcp-knowledge ({name})")
        return KnowledgeProxy(client, variant=name)
    retriever = QdrantRetriever.named(name)
    try:
        retriever.warm_up()
    except Exception as exc:  # missing deps, Qdrant down, no index
        log(f"!! RAG OFF ({name}): {type(exc).__name__}. The agent runs without policy documents.")
        return None
    return retriever


async def amain(args: argparse.Namespace) -> int:
    log = file_logger(args.log or args.out.with_suffix(args.out.suffix + ".log"))
    only = set(filter(None, args.only.split(","))) or None
    scenarios = load_scenarios(args.scenarios, only)
    if not scenarios:
        log(f"!! no scenario in {args.scenarios}")
        return 2
    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S")
    log(f"== run_id={run_id} config={args.config} scenarios={len(scenarios)} rag={args.rag} model={model_label()} out={args.out}")
    try:  # preflight: Postgres (checkpoints, memory) must be up, or every scenario crashes at once
        import psycopg

        conn = await psycopg.AsyncConnection.connect(required_env("HARNESS_POSTGRES_URI"), connect_timeout=5)
        await conn.close()
    except Exception as exc:
        log(f"!! Postgres không kết nối được ({type(exc).__name__}): bật Docker (`docker start telesale-postgres`) rồi chạy lại.")
        return 3
    retriever = make_retriever(args.rag, log)
    make_agent = production_agents(retriever=retriever, observer=build_model())
    c5 = None
    if args.c5_synthetic:
        from core.c5 import C5Pipeline
        c5 = await C5Pipeline.open(synthetic_authorized=True)
    try:
        rows = await run_all(scenarios, args.config, args.out, run_id, make_agent, log,
                             closing_turn=not args.no_closing_turn, parallel=args.parallel, c5=c5,
                             feedback_out=args.c5_feedback_out)
    finally:
        if c5:
            await c5.close()
    return 0 if rows else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # psycopg async does not run on ProactorEventLoop (Windows default).
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
