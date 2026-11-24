"""Terminal chat gateway (`harness-chat`): one call through `CallAgent`, customer text from stdin.

A reused `--session-id` continues that call from its checkpoint.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from uuid import uuid4

from app import CallAgent
from config.env import load_env_file
from core.knowledge.retriever import RETRIEVERS, QdrantRetriever
from core.llm.factory import build_observer
from core.mcp.client import MCPClient
from core.mcp.proxies import KnowledgeProxy
from core.mcp.servers import local_servers, rag_via, tool_timeout_s
from core.memory.connect import open_db


async def run(args: argparse.Namespace) -> None:
    session_id = args.session_id or str(uuid4())
    load_env_file()
    print(f"Session: {session_id}\nNhập /quit để thoát.")

    via_mcp = args.rag != "none" and rag_via() == "mcp"
    retriever = None
    if args.rag != "none" and not via_mcp:
        retriever = QdrantRetriever.named(args.rag)
        try:
            retriever.warm_up()  # BGE-M3 load takes seconds; do it before the call starts
        except Exception as exc:  # missing deps, Qdrant down, no index
            print(f"!!! RAG TẮT ({args.rag}): {type(exc).__name__}\n!!! Agent chạy không có tài liệu chính sách.")
            retriever = None
    # Business systems, memory (and policy RAG with HARNESS_RAG_VIA=mcp) as MCP servers (stdio subprocesses).
    with MCPClient(local_servers(knowledge=via_mcp), timeout_s=tool_timeout_s()) as mcp:
        if via_mcp:
            retriever = KnowledgeProxy(mcp, variant=args.rag)
        async with open_db() as db:  # short-term checkpoint; long-term memory goes through mcp-memory
            agent = CallAgent(db, retriever=retriever, observer=build_observer(), mcp=mcp)
            identity = {k: v for k, v in (("phone", args.phone), ("zalo_id", args.zalo_id), ("fb_id", args.fb_id)) if v}
            await agent.start_call(session_id, identity, args.on)
            c5 = None
            c5_identity = None
            if args.c5_synthetic:
                from core.backoffice.improve import C5Pipeline, CallIdentity
                c5 = await C5Pipeline.open(synthetic_authorized=True)
                c5_identity = CallIdentity("cli", "", "", "", "", session_id)
            if c5:
                await c5.start(c5_identity)
            try:
                while (text := input("Khách: ").strip()) != "/quit":
                    if not text:
                        continue
                    if c5:
                        await c5.mark_changed(c5_identity)
                    print("Agent: ", end="", flush=True)
                    async for chunk in agent.respond_stream(session_id, text):
                        print(chunk, end="", flush=True)
                    print()
            finally:
                prior_error = sys.exc_info()[0] is not None
                result = None
                end_error = None
                try:
                    try:
                        result = await agent.end_call(session_id)
                    except BaseException as exc:
                        end_error = exc
                    try:
                        if c5:
                            state = (await agent.graph.aget_state(agent._config(session_id))).values
                            await c5.finish(c5_identity, state.get("messages", []), result,
                                            interrupted=prior_error or end_error is not None)
                    except BaseException as exc:
                        if not prior_error and end_error is None:
                            raise
                        print(f"C5 handoff failed: {type(exc).__name__}", file=sys.stderr)
                    if result:
                        print(f"[memory] outcome={result.outcome} writes={len(result.writes)} "
                              f"summary={'ok' if result.summary_ok else 'pending'}")
                    if end_error is not None and not prior_error:
                        raise end_error
                finally:
                    if c5:
                        await c5.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", default="")
    parser.add_argument("--on", default="2026-10-15", help="Call date; defaults to BTC reference_date")
    parser.add_argument("--phone", default="", help="Caller phone (hotline caller ID)")
    parser.add_argument("--zalo-id", default="", help="Zalo ID (Zalo OA chat)")
    parser.add_argument("--fb-id", default="", help="Facebook ID (Fanpage chat)")
    parser.add_argument("--rag", choices=[*sorted(RETRIEVERS), "none"], default="sparse_colbert",
                        help="Policy RAG variant (needs Qdrant + index); none = off")
    parser.add_argument("--c5-synthetic", action="store_true",
                        help="authorize C5 processing and model transmission of synthetic-only calls")
    args = parser.parse_args()
    # psycopg async does not run on ProactorEventLoop (Windows default).
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None) as runner:
        runner.run(run(args))


if __name__ == "__main__":
    main()
