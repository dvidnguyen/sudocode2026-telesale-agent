"""Memory của graph.

- Short-term: checkpointer Postgres async, lưu state (`messages`) theo `thread_id` = session_id.
  Dùng connection pool: nhiều cuộc gọi chạy đồng thời không phải xếp hàng trên một connection.
- Long-term: SQLite của `core/memory` (profile, episodes...), truyền vào node qua runtime context.
"""

from __future__ import annotations

import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from config.env import int_env, required_env
from core.memory.config import MemoryConfig
from core.memory.db import connect


@dataclass
class LoopContext:
    """Runtime context của một cuộc gọi: sống ngoài state, không lưu vào checkpoint."""

    long_term: sqlite3.Connection
    on: str  # YYYY-MM-DD, ngày của cuộc gọi. Tool BTC nhận `on` từ đây, không để LLM điền.


@asynccontextmanager
async def short_term_checkpointer(uri: str | None = None) -> AsyncIterator[AsyncPostgresSaver]:
    """Mở pool + checkpointer Postgres, tạo bảng nếu chưa có. URI: `HARNESS_POSTGRES_URI`."""
    async with AsyncConnectionPool(
        uri or required_env("HARNESS_POSTGRES_URI"),
        max_size=int_env("HARNESS_POSTGRES_POOL_SIZE", 10),
        # Ba tham số LangGraph yêu cầu: setup() cần autocommit, saver đọc row dạng dict,
        # prepare_threshold=0 tránh lỗi prepared statement khi đi qua pgbouncer.
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    ) as pool:
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        yield saver


def long_term_store(config: MemoryConfig | None = None) -> sqlite3.Connection:
    """Mở file SQLite long-term (`MEMORY_DB_PATH`). Gọi nhiều lần vẫn an toàn.

    Connection sqlite3 chỉ dùng được trên thread đã mở nó: gọi thẳng trong node async (cùng
    thread event loop) thì được, bọc `asyncio.to_thread` thì sẽ lỗi `ProgrammingError`.
    """
    return connect((config or MemoryConfig()).db_path)
