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
from core.loop.stores import open_stores


async def run(args: argparse.Namespace) -> None:
    session_id = args.session_id or str(uuid4())
    load_env_file()
    print(f"Session: {session_id}\nNhập /quit để thoát.")

    async with open_stores() as stores:
        agent = CallAgent(stores)
        await agent.start_call(session_id, {"phone": args.phone} if args.phone else {}, args.on)
        try:
            while (text := input("Khách: ").strip()) != "/quit":
                if text:
                    print(f"Agent: {await agent.respond(session_id, text)}")
        finally:
            await agent.end_call(session_id)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", default="")
    parser.add_argument("--on", default="2026-10-15", help="Call date; defaults to BTC reference_date")
    parser.add_argument("--phone", default="", help="Customer phone (call identity)")
    # psycopg async does not run on ProactorEventLoop (Windows default).
    asyncio.run(run(parser.parse_args()), loop_factory=asyncio.SelectorEventLoop if sys.platform == "win32" else None)


if __name__ == "__main__":
    main()
