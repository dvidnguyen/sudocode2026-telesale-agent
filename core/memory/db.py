"""Long-term memory nằm trong Postgres, dùng chung DB và pool với short-term (LangGraph checkpointer).

Ngày lưu kiểu DATE, luôn là ngày của cuộc gọi (`on`), không phải giờ máy; ra khỏi store thì đổi
lại thành chuỗi YYYY-MM-DD (`plain()`), nên API không đổi so với bản SQLite.
Id là UUIDv7 (`new_id()`), lưu TEXT để store trả về str và ORDER BY id ra đúng thứ tự ghi.
customer_id và session_id giữ nguyên mã của BTC (C001, S001...) để khớp CRM và kịch bản.
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import date

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.memory.config import MemoryConfig

SCHEMA = """
-- Định danh theo kênh → khách. Không UNIQUE(kind, value): 2 người có thể dùng chung một SĐT.
CREATE TABLE IF NOT EXISTS customer_identities (
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- 'phone' | 'zalo_id' | 'fb_id'
    value TEXT NOT NULL,
    UNIQUE (kind, value, customer_id)
);

-- Log thô từng lượt (như trace BTC), ghi sau mỗi lượt. Consolidation cuối cuộc đọc các dòng consolidated = false.
CREATE TABLE IF NOT EXISTS chat_log (
    id TEXT PRIMARY KEY,           -- UUIDv7
    session_id TEXT NOT NULL,
    customer_id TEXT,              -- NULL khi chưa xác định được khách
    channel TEXT NOT NULL,         -- 'hotline' | 'zalo_oa' | 'chat_fanpage'
    call_date DATE NOT NULL,
    turn INTEGER NOT NULL,         -- bắt đầu từ 1, như trace BTC
    customer_text TEXT NOT NULL,   -- đã mask PII
    agent_text TEXT NOT NULL,      -- '' nếu chưa trả lời
    tool_calls JSONB NOT NULL DEFAULT '[]',  -- [{name, args, result}], đã bỏ field nội bộ `_...`
    consolidated BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (session_id, turn)
);

-- Profile: fact bền về khách. Không UPDATE đè: giá trị mới là dòng mới, dòng cũ trỏ superseded_by sang nó.
CREATE TABLE IF NOT EXISTS profile_facts (
    id TEXT PRIMARY KEY,           -- UUIDv7
    customer_id TEXT NOT NULL,
    key TEXT NOT NULL,             -- chỉ key có trong MemoryConfig.ttl_days; TTL tra từ config lúc đọc
    value TEXT NOT NULL,           -- đã mask PII
    observed_at DATE NOT NULL,
    source_session_id TEXT,
    superseded_by TEXT REFERENCES profile_facts (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_customer ON profile_facts (customer_id, key);

-- Episodic: mỗi cuộc gọi một dòng. Tạo lúc mở cuộc, summary/outcome điền lúc kết thúc.
CREATE TABLE IF NOT EXISTS episodes (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    call_date DATE NOT NULL,
    summary TEXT,                  -- NULL tới khi consolidate
    outcome TEXT,
    seq BIGINT GENERATED ALWAYS AS IDENTITY  -- thứ tự mở cuộc, phân định 2 cuộc cùng ngày
);
CREATE INDEX IF NOT EXISTS idx_episodes_customer ON episodes (customer_id, call_date);

-- Việc xảy ra trong cuộc, chỉ thêm không sửa. Event tool ghi trong lượt, event LLM ghi cuối cuộc.
CREATE TABLE IF NOT EXISTS episode_events (
    id TEXT PRIMARY KEY,           -- UUIDv7
    session_id TEXT NOT NULL REFERENCES episodes (session_id) ON DELETE CASCADE,
    customer_id TEXT,
    channel TEXT NOT NULL,
    call_date DATE NOT NULL,
    turn INTEGER,
    type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}',
    source TEXT NOT NULL,          -- 'tool' | 'llm' | 'crm_seed'
    ref_event_id TEXT REFERENCES episode_events (id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_events_customer ON episode_events (customer_id, type);
CREATE INDEX IF NOT EXISTS idx_events_session ON episode_events (session_id, turn);
"""


def _uuid7_fallback() -> uuid.UUID:
    """UUIDv7 theo RFC 9562 cho Python < 3.14: 48 bit mili giây Unix + 74 bit ngẫu nhiên.
    Hai id trong cùng một mili giây không đảm bảo tăng dần (bản 3.14 có counter nên đảm bảo)."""
    value = (time.time_ns() // 1_000_000) << 80 | int.from_bytes(os.urandom(10), "big")
    value = (value & ~(0xF << 76)) | (0x7 << 76)  # version 7
    value = (value & ~(0x3 << 62)) | (0x2 << 62)  # variant RFC 9562
    return uuid.UUID(int=value)


def new_id() -> str:
    """UUIDv7: phần đầu là thời gian nên ORDER BY id = thứ tự ghi. Thứ tự lượt vẫn lấy theo chat_log.turn."""
    return str(uuid.uuid7() if hasattr(uuid, "uuid7") else _uuid7_fallback())


def plain(row: dict) -> dict:
    """Row Postgres → dict như bản SQLite: DATE thành chuỗi YYYY-MM-DD."""
    return {k: v.isoformat() if isinstance(v, date) else v for k, v in row.items()}


def open_pool(config: MemoryConfig | None = None, uri: str | None = None) -> AsyncConnectionPool:
    """Pool chưa mở, dùng `async with open_pool() as pool:`. Cùng pool cho checkpointer và memory.

    Ba tham số connection LangGraph checkpointer yêu cầu: setup() cần autocommit, saver đọc row
    dạng dict, prepare_threshold=0 tránh lỗi prepared statement khi đi qua pgbouncer.
    """
    config = config or MemoryConfig()
    uri = uri or config.postgres_uri
    if not uri:
        raise RuntimeError("Missing required env var: HARNESS_POSTGRES_URI")
    return AsyncConnectionPool(
        uri,
        max_size=config.pool_size,
        open=False,
        kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
    )


async def init_schema(pool: AsyncConnectionPool) -> None:
    """Tạo bảng nếu chưa có. Gọi nhiều lần vẫn an toàn."""
    async with pool.connection() as conn:
        # Nhiều câu lệnh trong một lần execute phải tắt prepared statement.
        await conn.execute(SCHEMA, prepare=False)
