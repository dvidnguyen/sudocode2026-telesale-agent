"""Wiring: lắp một CallAgent từ các phần. Gateway chỉ gọi start_call → respond → end_call.

Thứ tự lắp: config → db → memory → tools → llm. Muốn hiểu hệ thống thì đọc file này trước.
`conn` và `llm` truyền từ ngoài vào được: eval dùng DB ":memory:" và LLM giả mà không cần mock riêng.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from config.env import load_env_file


@dataclass
class CallState:
    """Working memory của một cuộc gọi: sống trong RAM, hết cuộc gọi thì bỏ."""

    session_id: str
    identity: dict  # {"phone": ...} | {"zalo_id": ...} | {"fb_id": ...}
    on: str  # YYYY-MM-DD, ngày của cuộc gọi. Mọi tool và TTL tính theo ngày này.
    history: list[dict] = field(default_factory=list)


class CallAgent:
    def __init__(self, conn: sqlite3.Connection | None = None, llm=None, memory_enabled: bool = True):
        load_env_file()
        # False = config baseline_no_memory của đề: cùng code, chỉ bỏ đọc/ghi memory.
        self.memory_enabled = memory_enabled
        self.conn = conn  # TODO(B2): conn or connect(MemoryConfig().db_path)
        self.llm = llm  # TODO: llm or create_llm_client(...)
        # TODO(B3): self.profile = ProfileStore(self.conn); self.episodes = EpisodeStore(self.conn)
        self.calls: dict[str, CallState] = {}

    def start_call(self, session_id: str, identity: dict, on: str) -> dict:
        """Khách gọi tới: mở working memory và trả Call Brief."""
        self.calls[session_id] = CallState(session_id, identity, on)
        # TODO(B5): build_brief(identity, on) khi memory_enabled, đo call_brief_latency_ms
        return {}

    def respond(self, session_id: str, text: str) -> str:
        """Một lượt: thêm câu khách vào history → loop LLM ↔ tools → ghi chat_log."""
        call = self.calls[session_id]
        call.history.append({"role": "user", "content": text})
        # TODO: loop LLM ↔ tools (truyền `on=call.on`), ghi chat_log theo từng lượt
        raise NotImplementedError

    def end_call(self, session_id: str) -> None:
        """Hết cuộc gọi: bỏ working memory, distill vào profile và episodes."""
        self.calls.pop(session_id)
        # TODO(B4): consolidate(...) khi memory_enabled
