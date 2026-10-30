"""Storage for both memory layers, opened on one Postgres pool.

- Short-term: `AsyncPostgresSaver` checkpointer; persists `CallState` per `thread_id` (= session_id).
- Long-term: `LongTermMemory` (profile facts, episodes); reaches nodes and tools via `LoopContext`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from core.memory import LongTermMemory
from core.memory.config import MemoryConfig
from core.memory.db import init_schema, open_pool


@dataclass
class Stores:
    checkpointer: AsyncPostgresSaver
    long_term_memory: LongTermMemory


@asynccontextmanager
async def open_stores(config: MemoryConfig | None = None, uri: str | None = None) -> AsyncIterator[Stores]:
    """Open the pool (`HARNESS_POSTGRES_URI`) and ensure checkpoint + long-term tables exist."""
    async with open_pool(config, uri) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        await init_schema(pool)
        yield Stores(checkpointer=checkpointer, long_term_memory=LongTermMemory(pool))
