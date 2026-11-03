"""Runtime context (`context_schema`): dependencies available to nodes and tools, never checkpointed."""

from __future__ import annotations

from dataclasses import dataclass

from core.memory import LongTermMemory


@dataclass
class LoopContext:
    long_term_memory: LongTermMemory | None = None  # None = baseline_no_memory (no long-term reads/writes) 
