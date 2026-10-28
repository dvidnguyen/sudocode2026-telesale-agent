from __future__ import annotations

import argparse
import sys
from uuid import uuid4

from AgentHarness.graph import graph


def main() -> None:
    """Chạy hội thoại CLI với short-term memory SQLite."""
    sys.stdout.reconfigure(encoding="utf-8")
    args = argparse.ArgumentParser()
    args.add_argument("--customer-id", default="")
    options = args.parse_args()
    session_id = str(uuid4())
    print(f"Session: {session_id}")
    print("Nhập /quit để thoát.")
    while True:
        text = input("Bạn: ").strip()
        if text == "/quit":
            break
        if not text:
            continue
        result = graph.invoke(
            {
                "request": {
                    "session_id": session_id,
                    "channel": "cli",
                    "channel_identity": "local",
                    "customer_id": options.customer_id,
                    "text": text,
                }
            },
            {"configurable": {"thread_id": session_id}},
        )
        print(f"Agent: {result['answer']}")

if __name__ == "__main__":
    main()
