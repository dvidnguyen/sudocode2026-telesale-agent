"""`Judge`: the Jev calls of the two wired checkpoints, verify (after the reply) and approve (before a guarded tool).
Never raises into the turn: an API error is returned as `{"error": ...}` (an error is not a "no").
`HARNESS_JUDGE`: off (default) | shadow (ask, record, never act) | on (act per the decision table); a checkpoint can
differ from the global mode with `HARNESS_JUDGE_VERIFY` / `HARNESS_JUDGE_APPROVE` (rollout one checkpoint at a time)."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from langsmith import traceable

from config.env import optional_env
from core.agent.judge import questions
from core.agent.judge.decide import tool_decision, verify_decision
from core.observability.tracing import scrub

log = logging.getLogger(__name__)

Ask = Callable[[dict, dict], Awaitable[dict]]  # (state, questions) → {key: float | {"score", "probabilities", "confidence"} | {"choice", "probabilities"}}


class JudgeUnavailable(Exception):
    """The judge API could not answer (network, auth, timeout)."""


def _answers_of(response) -> dict:
    out: dict = {}
    for key, a in response.nouls.items():
        out[key] = a.noul
    for key, a in response.scores.items():
        out[key] = {"score": a.score, "probabilities": {int(k): v for k, v in a.probabilities.items()}, "confidence": a.confidence}
    for key, a in response.choices.items():
        out[key] = {"choice": a.choice, "probabilities": dict(a.probabilities)}
    return out


def _mode(value: str, var: str) -> str:
    value = value.lower()
    if value not in ("off", "shadow", "on"):
        raise ValueError(f"{var} must be off | shadow | on, got {value!r}")
    return value


class Judge:
    def __init__(self, mode: str | None = None, model: str | None = None, ask: Ask | None = None, timeout_s: float = 3.0,
                 verify_mode: str | None = None, approve_mode: str | None = None):
        self.mode = _mode(mode or optional_env("HARNESS_JUDGE", "off"), "HARNESS_JUDGE")
        self.verify_mode = _mode(verify_mode or optional_env("HARNESS_JUDGE_VERIFY", self.mode), "HARNESS_JUDGE_VERIFY")
        self.approve_mode = _mode(approve_mode or optional_env("HARNESS_JUDGE_APPROVE", self.mode), "HARNESS_JUDGE_APPROVE")
        self.model = model or optional_env("TYPESAFE_MODEL", "jev-1.14.0")
        self.timeout_s = timeout_s
        self._ask = ask
        self._client = None

    @property
    def enabled(self) -> bool:
        """Verify checkpoint on (kept name: the observe step asks this)."""
        return self.verify_mode != "off"

    @property
    def approve_enabled(self) -> bool:
        return self.approve_mode != "off"

    async def _jev(self, state: dict, qs: dict) -> dict:
        if self._client is None:
            from typesafe_sdk import AsyncTypeSafeClient  # lazy: the SDK is only needed when the judge is on
            self._client = AsyncTypeSafeClient(model=self.model, timeout=self.timeout_s)
        return _answers_of(await self._client.system_one(state=state, questions=qs))

    # LangSmith runs (no-op unless LANGSMITH_TRACING=true): input = the state Jev read, output = answers + decision.
    @traceable(name="jev.verify", run_type="chain", process_inputs=lambda raw: scrub({"state": raw.get("state")}),
               process_outputs=scrub)
    async def verify(self, state: dict) -> dict:
        """Ask the verify questions about `state` → {"version", "model", "ms", "answers", "decision"} or {"error"}."""
        ask = self._ask or self._jev
        started = time.perf_counter()
        try:
            answers = await ask(state, questions.VERIFY)
        except Exception as exc:  # the judge must never break a turn; record and move on
            log.warning("judge failed: %s", type(exc).__name__)
            return {"version": questions.VERSION, "model": self.model, "error": type(exc).__name__,
                    "ms": round((time.perf_counter() - started) * 1000)}
        out = {"version": questions.VERSION, "model": self.model, "ms": round((time.perf_counter() - started) * 1000),
               "answers": answers, "decision": verify_decision(answers, self.verify_mode)}
        if self.verify_mode == "shadow":
            out["state"] = state  # kept so the answers can be rerun with new wording (PII already masked)
        return out

    @traceable(name="jev.approve", run_type="chain",
               process_inputs=lambda raw: scrub({"tool": raw.get("tool"), "state": raw.get("state")}), process_outputs=scrub)
    async def approve(self, state: dict, tool: str) -> dict:
        """Ask the approve questions of `tool` about `state` → {"tool", "version", "model", "ms", "answers", "decision"}
        or {"tool", ..., "error"}. Synchronous in the turn (the tool waits), so `timeout_s` bounds the cost."""
        ask = self._ask or self._jev
        qs = {k: questions.APPROVE[k] for k in questions.APPROVE_QUESTIONS.get(tool, ())}
        started = time.perf_counter()
        try:
            answers = await ask(state, qs)
        except Exception as exc:
            log.warning("judge (approve %s) failed: %s", tool, type(exc).__name__)
            return {"tool": tool, "version": questions.VERSION, "model": self.model, "error": type(exc).__name__,
                    "ms": round((time.perf_counter() - started) * 1000)}
        out = {"tool": tool, "version": questions.VERSION, "model": self.model, "ms": round((time.perf_counter() - started) * 1000),
               "answers": answers, "decision": tool_decision(tool, answers, self.approve_mode)}
        if self.approve_mode == "shadow":
            out["state"] = state
        return out
