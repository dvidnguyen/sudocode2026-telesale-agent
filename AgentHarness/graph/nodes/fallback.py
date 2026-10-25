from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.guardrails import FALLBACK


async def fallback(state: HarnessState, ctx: TurnContext):
    return {"answer": FALLBACK, "draft": FALLBACK, "status": "fallback"}
