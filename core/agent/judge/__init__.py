"""Guard layer 2: typed judgments from Jev (TypeSafe System One) about a finished turn; code decides.

- `questions.py`: every question, criterion and threshold, versioned. The one file reviewers edit.
- `client.py`: `Judge` — sends a state and the questions, returns probabilities; `HARNESS_JUDGE=off|shadow|on`,
  per checkpoint `HARNESS_JUDGE_VERIFY` / `HARNESS_JUDGE_APPROVE`.
- `decide.py`: decision tables, pure code, no API (`verify_decision`, `tool_decision`, `BLOCKING_TOOLS`).
- `state.py`: builds the `verify` state (turn, docs, version note) and the `approve` state (read-back, customer
  answers, tool args) from the checkpointed messages (PII already masked).
Checkpoints wired: verify in `CallAgent._observe` (after the reply), approve in the graph node `approve` (before
`order__create`, `handoff__transfer`, `privacy__delete_data`). Design: docs/architecture/pipeline/guardrail.md, specs
docs/specs/guard-verify.md, guard-approve-tool.md.
"""

from core.agent.judge.client import Judge, JudgeUnavailable
from core.agent.judge.decide import tool_decision, verify_decision
from core.agent.judge.state import approve_state, verify_state

__all__ = ["Judge", "JudgeUnavailable", "approve_state", "tool_decision", "verify_decision", "verify_state"]
