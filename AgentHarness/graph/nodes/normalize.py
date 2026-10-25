"""Normalize input in private runtime; only sanitized text reaches checkpoints."""

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.guardrails import redact
from AgentHarness.normalization import normalize as normalize_text


async def normalize(state: HarnessState, ctx: TurnContext):
    text = normalize_text(ctx.request.text, ctx.request.call_date.isoformat())
    return {"text": redact(text, ctx.vault)}
