"""Mở memory của graph. Cả hai tầng nằm trong một Postgres, dùng chung một connection pool.

- Short-term: LangGraph checkpointer, lưu state (`messages`) theo `thread_id` = session_id.
- Long-term: `core.memory.Memory` (profile, episodes...), truyền vào node qua `LoopContext`.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from core.memory import Memory
from core.memory.config import MemoryConfig
from core.memory.db import init_schema, open_pool


@dataclass
class Stores:
    checkpointer: AsyncPostgresSaver
    memory: Memory


@asynccontextmanager
async def open_stores(config: MemoryConfig | None = None, uri: str | None = None) -> AsyncIterator[Stores]:
    """Mở pool (`HARNESS_POSTGRES_URI`), tạo bảng checkpoint + long-term nếu chưa có."""
    async with open_pool(config, uri) as pool:
        checkpointer = AsyncPostgresSaver(pool)
        await checkpointer.setup()
        await init_schema(pool)
        yield Stores(checkpointer=checkpointer, memory=Memory(pool))
