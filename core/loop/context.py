"""Runtime context của graph (`context_schema`): tham số của một cuộc gọi, không lưu vào checkpoint."""

from __future__ import annotations

from dataclasses import dataclass

# Import thật, không để trong TYPE_CHECKING: `ToolRuntime[LoopContext]` khiến pydantic resolve annotation lúc chạy.
from core.memory import Memory


@dataclass
class LoopContext:
    on: str  # YYYY-MM-DD, ngày của cuộc gọi. Tool BTC nhận `on` từ đây, không để LLM điền.
    memory: Memory | None = None  # None = cấu hình baseline_no_memory
