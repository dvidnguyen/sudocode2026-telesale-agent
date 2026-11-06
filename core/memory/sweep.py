"""Sweep: finish calls whose end-of-call extraction failed (`episodes.summary IS NULL`).

`python -m core.memory.sweep` re-runs `extract` on the checkpointed messages of each such session and closes
the episode. Facts and events were already written at `end_call`; only summary / outcome are missing.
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


async def _main() -> None:
    from app import CallAgent
    from config.env import load_env_file
    from core.loop.llm import build_model
    from core.memory.connect import open_db

    load_env_file()
    async with open_db() as db:
        agent = CallAgent(db)
        print(f"closed {await sweep(db.long_term_memory, build_model(), agent.graph)} episode(s)")


if __name__ == "__main__":
    asyncio.run(_main())
