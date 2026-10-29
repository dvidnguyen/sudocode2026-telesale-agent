"""Chat thử trên terminal: python -m core.loop [--session-id ID] [--on YYYY-MM-DD]

Cùng session-id thì đọc lại được lịch sử (short-term Postgres).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from uuid import uuid4

from config.env import load_env_file
from core.loop.graph import build_graph
from core.loop.memory import LoopContext, long_term_store, short_term_checkpointer


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", default="")
    parser.add_argument("--on", default="2026-10-15", help="Ngày cuộc gọi; mặc định reference_date của BTC")
    args = parser.parse_args()
    session_id = args.session_id or str(uuid4())
    load_env_file()
    print(f"Session: {session_id}\nNhập /quit để thoát.")

    context = LoopContext(long_term=long_term_store(), on=args.on)
    async with short_term_checkpointer() as checkpointer:
        graph = build_graph(checkpointer=checkpointer)
        config = {"configurable": {"thread_id": session_id}}
        while (text := input("Khách: ").strip()) != "/quit":
            if not text:
                continue
            result = await graph.ainvoke(
                {"messages": [{"role": "user", "content": text}]}, config, context=context
            )
            print(f"Agent: {result['messages'][-1].content}")


if __name__ == "__main__":
    # psycopg async không chạy được trên ProactorEventLoop (mặc định của Windows).
    asyncio.run(main(), loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None)
