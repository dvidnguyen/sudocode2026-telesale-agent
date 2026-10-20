from __future__ import annotations

from telesale_agent.config.llm_config import LLMRole
from telesale_agent.llm.types import LLMClient


class RoleProviderRotator:
    def __init__(self, pools: dict[LLMRole, list[LLMClient]]):
        self._pools = pools
        self._cursors: dict[LLMRole, int] = {"customer": 0, "agent": 0}

        for role in ("customer", "agent"):
            if not pools.get(role):
                raise RuntimeError(f"Provider pool for role={role} is empty.")

    def next(self, role: LLMRole) -> LLMClient:
        pool = self._pools[role]
        cursor = self._cursors[role]
        self._cursors[role] = (cursor + 1) % len(pool)
        return pool[cursor]
