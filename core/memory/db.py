"""Một file SQLite giữ toàn bộ memory. Mở bằng tay: sqlite3 data/memory.db '.tables'

Ngày lưu dạng TEXT YYYY-MM-DD, luôn là ngày của cuộc gọi (`on`), không phải giờ máy.
Id do mình sinh là UUID (`new_id()`), lưu TEXT vì SQLite không có kiểu UUID. customer_id và
session_id giữ nguyên mã của BTC (C001, S001...) để khớp CRM và kịch bản.
"""

from __future__ import annotations

import os
import sqlite3
import time
import uuid
from pathlib import Path

SCHEMA = """
-- Định danh theo kênh → khách. Không UNIQUE(kind, value): 2 người có thể dùng chung một SĐT.
CREATE TABLE IF NOT EXISTS customer_identities (
    customer_id TEXT NOT NULL,
    kind TEXT NOT NULL,            -- 'phone' | 'zalo_id' | 'fb_id'
    value TEXT NOT NULL,
    UNIQUE (kind, value, customer_id)
);

-- Log thô từng lượt, ghi ngay trong cuộc gọi. Consolidation đọc các dòng consolidated = 0.
CREATE TABLE IF NOT EXISTS chat_log (
    id TEXT PRIMARY KEY NOT NULL,  -- UUID; SQLite cho TEXT PRIMARY KEY nhận NULL nếu thiếu NOT NULL
    session_id TEXT NOT NULL,
    customer_id TEXT,              -- NULL khi chưa xác định được khách (SĐT chung)
    turn INTEGER NOT NULL,
    role TEXT NOT NULL,            -- 'customer' | 'agent'
    content TEXT NOT NULL,         -- đã mask PII
    call_date TEXT NOT NULL,
    consolidated INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_chat_session ON chat_log (session_id, turn);

-- Semantic / profile: fact bền về khách. Không UPDATE đè: giá trị mới là dòng mới,
-- dòng cũ trỏ superseded_by sang nó, nên vẫn còn lịch sử cho timeline bộ nhớ.
CREATE TABLE IF NOT EXISTS profile_facts (
    id TEXT PRIMARY KEY NOT NULL,  -- UUID; SQLite cho TEXT PRIMARY KEY nhận NULL nếu thiếu NOT NULL
    customer_id TEXT NOT NULL,
    key TEXT NOT NULL,             -- chỉ key có trong MemoryConfig.ttl_days
    value TEXT NOT NULL,           -- đã mask PII
    observed_at TEXT NOT NULL,
    ttl_days INTEGER,              -- NULL = không hết hạn
    source_session_id TEXT,
    superseded_by TEXT REFERENCES profile_facts (id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS idx_facts_customer ON profile_facts (customer_id, key);

-- Episodic: mỗi cuộc gọi một dòng, viết lúc kết thúc cuộc gọi.
CREATE TABLE IF NOT EXISTS episodes (
    session_id TEXT PRIMARY KEY,
    customer_id TEXT NOT NULL,
    channel TEXT,                  -- 'hotline' | 'zalo' | 'fb' ...
    call_date TEXT NOT NULL,
    summary TEXT NOT NULL,
    open_items TEXT NOT NULL DEFAULT '[]',  -- JSON: giá đã báo, SKU đang cân nhắc, hẹn gọi lại
    outcome TEXT                   -- 'chot_don' | 'hen_goi_lai' | 'chuyen_may' | 'tu_choi'
);
CREATE INDEX IF NOT EXISTS idx_episodes_customer ON episodes (customer_id, call_date);
"""


def _uuid7_fallback() -> uuid.UUID:
    """UUIDv7 theo RFC 9562 cho Python < 3.14: 48 bit mili giây Unix + 74 bit ngẫu nhiên.
    Hai id trong cùng một mili giây không đảm bảo tăng dần (bản 3.14 có counter nên đảm bảo)."""
    value = (time.time_ns() // 1_000_000) << 80 | int.from_bytes(os.urandom(10), "big")
    value = (value & ~(0xF << 76)) | (0x7 << 76)  # version 7
    value = (value & ~(0x3 << 62)) | (0x2 << 62)  # variant RFC 9562
    return uuid.UUID(int=value)


def new_id() -> str:
    """UUIDv7 cho chat_log.id và profile_facts.id: phần đầu là thời gian nên id sinh sau
    lớn hơn, ORDER BY id ra đúng thứ tự ghi. Thứ tự lượt trong một cuộc vẫn lấy theo chat_log.turn."""
    return str(uuid.uuid7() if hasattr(uuid, "uuid7") else _uuid7_fallback())


def connect(path: Path | str) -> sqlite3.Connection:
    """Mở (hoặc tạo) DB và đảm bảo đủ bảng. Gọi nhiều lần trên cùng file vẫn an toàn."""
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row  # đọc row như dict: row["value"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite mặc định tắt
    conn.execute("PRAGMA busy_timeout = 3000")  # chờ thay vì báo "database is locked"
    conn.executescript(SCHEMA)
    return conn
