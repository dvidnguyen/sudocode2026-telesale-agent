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
from core.loop.knowledge import RETRIEVERS, QdrantRetriever
from core.loop.llm import build_model
from core.mcp.client import MCPClient
from core.mcp.servers import local_servers, tool_timeout_s
from core.memory.connect import open_db


async def run(args: argparse.Namespace) -> None:
    session_id = args.session_id or str(uuid4())
    load_env_file()
    print(f"Session: {session_id}\nNhập /quit để thoát.")

    retriever = None
    if args.rag != "none":
        retriever = QdrantRetriever.named(args.rag)
        try:
            retriever.warm_up()  # BGE-M3 load takes seconds; do it before the call starts
        except Exception as exc:  # missing deps, Qdrant down, no index
            print(f"!!! RAG TẮT ({args.rag}): {type(exc).__name__}: {exc}\n!!! Agent chạy không có tài liệu chính sách.")
            retriever = None
    # Business systems and memory as MCP servers (stdio subprocesses of this interpreter).
    with MCPClient(local_servers(), timeout_s=tool_timeout_s()) as mcp:
        async with open_db() as db:  # short-term checkpoint; long-term memory goes through mcp-memory
            agent = CallAgent(db, retriever=retriever, observer=build_model(), mcp=mcp)
            identity = {k: v for k, v in (("phone", args.phone), ("zalo_id", args.zalo_id), ("fb_id", args.fb_id)) if v}
            await agent.start_call(session_id, identity, args.on)
            try:
                while (text := input("Khách: ").strip()) != "/quit":
                    if not text:
                        continue
                    print("Agent: ", end="", flush=True)
                    async for chunk in agent.respond_stream(session_id, text):
                        print(chunk, end="", flush=True)
                    print()
            finally:
                result = await agent.end_call(session_id)
                if result:
                    print(f"[memory] outcome={result.outcome} writes={len(result.writes)} "
                          f"summary={'ok' if result.summary_ok else 'pending'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", default="")
    parser.add_argument("--on", default="2026-10-15", help="Call date; defaults to BTC reference_date")
    parser.add_argument("--phone", default="", help="Caller phone (hotline caller ID)")
    parser.add_argument("--zalo-id", default="", help="Zalo ID (Zalo OA chat)")
    parser.add_argument("--fb-id", default="", help="Facebook ID (Fanpage chat)")
    parser.add_argument("--rag", choices=[*sorted(RETRIEVERS), "none"], default="sparse_colbert",
                        help="Policy RAG variant (needs Qdrant + index); none = off")
    # psycopg async does not run on ProactorEventLoop (Windows default).
    asyncio.run(run(parser.parse_args()), loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None)


if __name__ == "__main__":
    main()
