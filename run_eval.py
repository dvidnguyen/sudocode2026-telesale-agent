"""Entry point BTC runs for cross-grading (`BTC-Data-Vong1-TEAMS/README.md`, "Quy trình chấm chéo"):

    python run_eval.py --scenarios <dir> --config full|baseline_no_memory --out trace.jsonl

Runs every scenario of `<dir>` through the real harness (`CallAgent`, the MCP servers,
Postgres for memory) and writes one trace line per agent turn in `schemas/trace_log.schema.json` format.
Score with BTC's script:

    python BTC-Data-Vong1-TEAMS/eval/reference_eval.py --scenarios <dir> --trace full.jsonl --baseline baseline.jsonl

or `python -m eval.runners.score` (same numbers + the A.6 table as markdown). Needs `.env` with the key of each
provider in use and `HARNESS_POSTGRES_URI` (`.env.example`; `bash scripts/init_data.sh`). Models come from
`HARNESS_RUNTIME` (config/runtime.json) or, with "env", from the variables.
Policy RAG is required: the run stops (exit 5) if a probe search returns nothing; `--rag none` runs without it.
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

from core.knowledge.retriever import RETRIEVERS, QdrantRetriever  # noqa: E402
from core.mcp.servers import rag_via  # noqa: E402
from config.env import required_env  # noqa: E402
from core.llm.factory import model_label  # noqa: E402
from core.llm.factory import build_observer, observer_is_agent, observer_label  # noqa: E402
from core.agent.observe import observe_version  # noqa: E402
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
    ap.add_argument("--force", action="store_true",
                    help="run a `report` set even when the tree is dirty, the observer shares the agent's family, or RAG is off (recorded)")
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
    return QdrantRetriever.named(name)


PROBE_QUERY = "chính sách đổi trả trong bao nhiêu ngày"
PROBE_TIMEOUT_S = 900  # the first search may download and load the embedding model


async def rag_problem(retriever) -> str | None:
    """One real search before the run. Returns why RAG does not work, or None (also when RAG is off by choice).

    The per-turn retrievers swallow errors and return no docs, so a missing index would otherwise go unnoticed."""
    if retriever is None:
        return None
    try:
        client = getattr(retriever, "_c", None)
        if client is not None:  # KnowledgeProxy: call the server directly to see its error
            data = await client.call("knowledge", "knowledge__search",
                                     {"query": PROBE_QUERY, "variant": retriever.variant}, timeout_s=PROBE_TIMEOUT_S)
            if data.get("error"):
                return str(data["error"])
            docs = data.get("docs")
        else:
            await asyncio.to_thread(retriever.warm_up)
            docs = await retriever.search(PROBE_QUERY)
    except Exception as exc:  # missing deps, Qdrant down, dead server
        return type(exc).__name__
    return None if docs else "probe search returned no documents (Qdrant down or index not built)"


async def amain(args: argparse.Namespace) -> int:
    log = file_logger(args.log or args.out.with_suffix(args.out.suffix + ".log"))
    only = set(filter(None, args.only.split(","))) or None
    scenarios = load_scenarios(args.scenarios, only)
    if not scenarios:
        log(f"!! no scenario in {args.scenarios}")
        return 2
    run_id = args.run_id or time.strftime("%Y%m%d-%H%M%S")
    from eval.runners.run_scenarios import stored_runtime  # noqa: E402

    if (runtime := stored_runtime()) is not None:  # HARNESS_RUNTIME=db: the gateway's saved config, mirrored to env
        log(f"== runtime={os.environ.get('HARNESS_RUNTIME')} roles={ {k: f'{v.provider}/{v.model}' for k, v in runtime.roles.items()} } "
            f"judge verify={runtime.judge.verify} approve={runtime.judge.approve} rag={runtime.switches.rag} "
            f"filler={runtime.switches.filler}")
    log(f"== run_id={run_id} config={args.config} scenarios={len(scenarios)} rag={args.rag} model={model_label()} "
        f"observer={observer_label()} out={args.out}")
    if observer_is_agent():
        log("!! observer = model của agent: intent, câu hỏi và claim chính sách do chính agent tự trích, nên HR / RQR / CCR "
            "tự chấm. Đặt HARNESS_OBSERVER_PROVIDER (và HARNESS_OBSERVER_MODEL) sang model khác họ trước khi dùng số đo.")
    try:  # preflight: Postgres (checkpoints, memory) must be up, or every scenario crashes at once
        import psycopg

        conn = await psycopg.AsyncConnection.connect(required_env("HARNESS_POSTGRES_URI"), connect_timeout=5)
        await conn.close()
    except Exception as exc:
        log(f"!! Postgres không kết nối được ({type(exc).__name__}): bật Docker (`docker start telesale-postgres`) rồi chạy lại.")
        return 3
    retriever = make_retriever(args.rag, log)
    if problem := await rag_problem(retriever):
        log(f"!! RAG does not work ({args.rag}): {problem}. Run `bash scripts/init_data.sh`, "
            "or pass `--rag none` to run without policy documents on purpose.")
        return 5
    from eval import protocol  # noqa: E402

    try:
        protocol.register(Path(args.scenarios), out=str(args.out), config=args.config, observer=observer_label(),
                          instrument=observe_version(), model=model_label(), judge=os.environ.get("HARNESS_JUDGE", "off"),
                          n_scenarios=len(scenarios), run_id=run_id, rag=args.rag, rag_via=rag_via(),
                          parallel=args.parallel, no_closing_turn=args.no_closing_turn, force=args.force, log=log)
    except protocol.ProtocolError as exc:
        log(f"!! {exc}")
        return 4
    make_agent = production_agents(retriever=retriever, observer=build_observer())
    c5 = None
    if args.c5_synthetic:
        from core.backoffice.improve import C5Pipeline
        c5 = await C5Pipeline.open(synthetic_authorized=True)
    try:
        rows = await run_all(scenarios, args.config, args.out, run_id, make_agent, log,
                             closing_turn=not args.no_closing_turn, parallel=args.parallel, c5=c5,
                             feedback_out=args.c5_feedback_out)
    finally:
        if c5:
            await c5.close()
    if rows:
        fell = [r for r in rows if r.get("_note_source") not in (None, "llm")]
        if fell:  # the observer model failed on these turns: their labels are rules only, which changes HR / RQR / CCR
            log(f"!! observer: {len(fell)}/{len(rows)} lượt không trích được bằng model (lùi về luật, note_source=llm_failed); "
                "nhãn các lượt này khác hẳn, xem trace trước khi tin số đo.")
        else:
            log(f"== observer: {len(rows)}/{len(rows)} lượt trích bằng model ({observer_label()}, bộ đo {observe_version()})")
    return 0 if rows else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    # psycopg async does not run on ProactorEventLoop (Windows default).
    loop_factory = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    with asyncio.Runner(loop_factory=loop_factory) as runner:
        return runner.run(amain(args))


if __name__ == "__main__":
    sys.exit(main())
