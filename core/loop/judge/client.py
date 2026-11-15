"""`Judge`: one call per turn to Jev with the verify questions. Never raises into the turn: an API error is
returned as `{"error": ...}` (an error is not a "no"). `HARNESS_JUDGE`: off (default) | shadow (ask, record,
never act) | on (act per the decision table)."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable

from config.env import optional_env
from core.loop.judge import questions
from core.loop.judge.decide import verify_decision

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


class Judge:
    def __init__(self, mode: str | None = None, model: str | None = None, ask: Ask | None = None, timeout_s: float = 3.0):
        self.mode = (mode or optional_env("HARNESS_JUDGE", "off")).lower()
        if self.mode not in ("off", "shadow", "on"):
            raise ValueError(f"HARNESS_JUDGE must be off | shadow | on, got {self.mode!r}")
        self.model = model or optional_env("TYPESAFE_MODEL", "jev-1.14.0")
        self.timeout_s = timeout_s
        self._ask = ask
        self._client = None

    @property
    def enabled(self) -> bool:
        return self.mode != "off"

    async def _jev(self, state: dict, qs: dict) -> dict:
        if self._client is None:
            from typesafe_sdk import AsyncTypeSafeClient  # lazy: the SDK is only needed when the judge is on
            self._client = AsyncTypeSafeClient(model=self.model, timeout=self.timeout_s)
        return _answers_of(await self._client.system_one(state=state, questions=qs))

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
               "answers": answers, "decision": verify_decision(answers, self.mode)}
        if self.mode == "shadow":
            out["state"] = state  # kept so the answers can be rerun with new wording (PII already masked)
        return out
