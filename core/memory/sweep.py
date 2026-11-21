"""Sweep: finish what `end_call` could not.

- `python -m core.memory.sweep`: episodes left without a summary (extraction failed) — re-run `extract` on the
  checkpointed messages and close them. Facts and events were already written.
- `python -m core.memory.sweep --pending`: calls queued in `logs/pending_consolidate.jsonl` because
  `mcp-memory` was unreachable at `end_call` — replay them through the memory server.
"""

from __future__ import annotations

import asyncio
import logging

from langchain_core.language_models import BaseChatModel

from core.identity.extract import mask
from core.memory import LongTermMemory
from core.memory.consolidate import extract, outcome_from_tools, tool_events

log = logging.getLogger(__name__)


async def open_episodes(memory: LongTermMemory) -> list[dict]:
    async with memory.pool.connection() as conn:
        cur = await conn.execute("SELECT * FROM episodes WHERE summary IS NULL ORDER BY call_date, seq")
        return [dict(r) for r in await cur.fetchall()]


async def sweep(memory: LongTermMemory, model: BaseChatModel, graph) -> int:
    """Close every open episode whose messages are still in the checkpoint. Returns the number closed."""
    closed = 0
    for episode in await open_episodes(memory):
        session_id = episode["session_id"]
        values = (await graph.aget_state({"configurable": {"thread_id": session_id}})).values
        messages = values.get("messages") or []
        if not messages:
            log.warning("sweep: no checkpoint for %s", session_id)
            continue
        extracted = await extract(model, messages, await memory.episodes.open_items(episode["customer_id"]),
                                  memory.profile.config)
        if extracted.summary is None:
            continue
        outcome = outcome_from_tools(tool_events(messages, str(episode["call_date"]))) or extracted.outcome
        await memory.episodes.close(session_id, mask(extracted.summary, {}, []), outcome)
        closed += 1
    return closed


async def replay_pending(call_tool, path=None) -> tuple[int, int]:
    """Replay queued consolidate calls. `call_tool(payload) -> dict` runs `memory__consolidate` (proxy or
    direct). Returns (written, still_pending); successful lines are removed from the file."""
    from core.memory.pending import PENDING_FILE, read_pending, write_pending

    path = path or PENDING_FILE
    left, written = [], 0
    for payload in read_pending(path):
        try:
            result = await call_tool(payload)
            if "error" in result:
                raise RuntimeError(result["error"])
            written += 1
        except Exception as exc:
            log.warning("pending %s still failing: %s", payload.get("session_id"), type(exc).__name__)
            left.append(payload)
    write_pending(left, path)
    return written, len(left)


async def _main(pending: bool) -> None:
    import sys

    from config.env import load_env_file
    from core.llm.factory import build_model
    from core.memory.connect import open_db

    load_env_file()
    if pending:
        from core.mcp.client import MCPClient
        from core.mcp.servers import local_servers

        with MCPClient(local_servers(), timeout_s=90) as mcp:
            async def call_tool(payload: dict) -> dict:
                return await mcp.call("memory", "memory__consolidate", payload, timeout_s=90)

            written, left = await replay_pending(call_tool)
            print(f"replayed {written} pending call(s), {left} left", file=sys.stderr)
        return
    from app import CallAgent

    async with open_db() as db:
        agent = CallAgent(db)
        print(f"closed {await sweep(db.long_term_memory, build_model(), agent.graph)} episode(s)")


if __name__ == "__main__":
    import sys

    asyncio.run(_main(pending="--pending" in sys.argv))
