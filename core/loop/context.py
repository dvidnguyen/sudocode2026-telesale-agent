"""Runtime context (`context_schema`): dependencies available to nodes and tools, never checkpointed."""

from __future__ import annotations

from dataclasses import dataclass

from core.mcp.proxies import MemoryProxy
from core.memory import LongTermMemory


@dataclass
class CallContext:
    # None = baseline_no_memory (no long-term reads/writes). `MemoryProxy` = over the mcp-memory server.
    long_term_memory: LongTermMemory | MemoryProxy | None = None
