"""Guard layer 2: typed judgments from Jev (TypeSafe System One) about a finished turn; code decides.

- `questions.py`: every question, criterion and threshold, versioned. The one file reviewers edit.
- `client.py`: `Judge` — sends a state and the questions, returns probabilities; `HARNESS_JUDGE=off|shadow|on`.
- `decide.py`: decision tables, pure code, no API.
- `state.py`: builds the `verify` state from the turn's messages, docs and version note (PII already masked).
Design: docs/architecture/guardrail.md, docs/specs/guard-verify.md.
"""

from core.loop.judge.client import Judge, JudgeUnavailable
from core.loop.judge.decide import verify_decision
from core.loop.judge.state import verify_state

__all__ = ["Judge", "JudgeUnavailable", "verify_decision", "verify_state"]
