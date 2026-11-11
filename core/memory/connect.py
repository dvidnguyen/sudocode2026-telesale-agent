"""Open the memory database: one Postgres pool for both memory layers.

`open_db()` opens the pool (`HARNESS_POSTGRES_URI`), creates the checkpoint and long-term tables if missing,
and yields `MemoryDB`:
- `checkpointer`: short-term, `AsyncPostgresSaver`; persists `CallState` per `thread_id` (= session_id).
- `long_term_memory`: `LongTermMemory` (profile facts, episodes); `CallAgent` passes it to nodes via `CallContext`.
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
class MemoryDB:
    checkpointer: AsyncPostgresSaver
    long_term_memory: LongTermMemory


@asynccontextmanager
async def open_db(config: MemoryConfig | None = None, uri: str | None = None) -> AsyncIterator[MemoryDB]:
    """Open the pool and create missing tables; the pool closes when the block exits."""
    async with open_pool(config, uri) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        await init_schema(pool)
        yield MemoryDB(checkpointer=checkpointer, long_term_memory=LongTermMemory(pool))
