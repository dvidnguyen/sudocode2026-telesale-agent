"""Token usage per LLM role, for the cost-per-call estimate (đề criterion 7).

- `UsageMeter`: LangChain callback; one per call session. Every model run that reports usage is added to its
  role, picked from the run tags: `reply` → agent, `decider` / `observer` / `extractor` by name, else `other`.
  Counts what was billed, including drafts and regenerations that never reached the customer.
- `of_message`: usage of one AIMessage (`usage_metadata`), e.g. the extractor reply returned by mcp-memory.

Usage dicts: {"input", "output", "cached", "calls"}; `cached` = input tokens served from the provider cache
(part of `input`, billed at the cached price).
"""

from __future__ import annotations

import threading
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult

ROLES = ("agent", "decider", "observer", "extractor", "other")
TAG_ROLE = {"reply": "agent", "decider": "decider", "observer": "observer", "extractor": "extractor"}


def empty() -> dict:
    return {"input": 0, "output": 0, "cached": 0, "calls": 0}


def of_message(message: Any) -> dict | None:
    """{"input", "output", "cached", "calls": 1} from an AIMessage's usage metadata; None when it has none."""
    u = getattr(message, "usage_metadata", None) or {}
    if not (u.get("input_tokens") or u.get("output_tokens")):
        return None
    details = u.get("input_token_details") or {}
    return {"input": int(u.get("input_tokens") or 0), "output": int(u.get("output_tokens") or 0),
            "cached": int(details.get("cache_read") or 0), "calls": 1}


def _of_result(response: LLMResult) -> dict | None:
    for gens in response.generations:
        for g in gens:
            found = of_message(getattr(g, "message", None))
            if found:
                return found
    usage = (response.llm_output or {}).get("token_usage") or {}  # non-chat path
    if usage.get("prompt_tokens") or usage.get("completion_tokens"):
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        return {"input": int(usage.get("prompt_tokens") or 0), "output": int(usage.get("completion_tokens") or 0),
                "cached": int(cached), "calls": 1}
    return None


def add(total: dict, usage: dict | None) -> dict:
    for k in ("input", "output", "cached", "calls"):
        total[k] = total.get(k, 0) + int((usage or {}).get(k) or 0)
    return total


def diff(after: dict[str, dict], before: dict[str, dict]) -> dict[str, dict]:
    """Per-role usage between two `UsageMeter.snapshot()`s; roles with no new call are left out."""
    out = {}
    for role, a in after.items():
        b = before.get(role) or empty()
        d = {k: a[k] - b.get(k, 0) for k in a}
        if d["calls"]:
            out[role] = d
    return out


def cost_usd(by_role: dict[str, dict], prices: dict[str, tuple[float | None, float | None]],
             cached_price: dict[str, float] | None = None) -> float | None:
    """USD of per-role usage; `prices` = role → (input, output) USD per 1M tokens. Cached input tokens cost the
    input price unless `cached_price[role]` is given (no invented discount). None when a role that ran has no price."""
    total = 0.0
    for role, u in by_role.items():
        if not (u.get("input") or u.get("output")):
            continue
        p_in, p_out = prices.get(role) or (None, None)
        if p_in is None or p_out is None:
            return None
        cached = min(int(u.get("cached") or 0), int(u.get("input") or 0))
        p_cached = (cached_price or {}).get(role, p_in)
        total += ((int(u.get("input") or 0) - cached) * p_in + cached * p_cached + int(u.get("output") or 0) * p_out) / 1e6
    return round(total, 6)


class UsageMeter(BaseCallbackHandler):
    """Sums provider-reported token usage per role (see module doc). Thread-safe: observe runs off the turn."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.totals: dict[str, dict] = {}

    def on_llm_end(self, response: LLMResult, *, tags: list[str] | None = None, **kwargs: Any) -> None:
        usage = _of_result(response)
        if not usage:
            return
        role = next((TAG_ROLE[t] for t in tags or [] if t in TAG_ROLE), "other")
        with self._lock:
            add(self.totals.setdefault(role, empty()), usage)

    def record(self, role: str, usage: dict | None) -> None:
        """Add usage measured outside a callback (observer note, extractor result from mcp-memory)."""
        if usage:
            with self._lock:
                add(self.totals.setdefault(role, empty()), usage)

    def snapshot(self) -> dict[str, dict]:
        with self._lock:
            return {r: dict(u) for r, u in self.totals.items()}
