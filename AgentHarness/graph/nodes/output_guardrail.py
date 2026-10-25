from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.guardrails import check_output


async def output_guardrail(state: HarnessState, ctx: TurnContext):
    verdict = check_output(state["draft"], state["tool_calls"], state["rag"])
    if state["draft_had_pii"]:
        verdict.action = "rewrite"
        verdict.reasons.append("pii_in_raw_draft")
    return {
        "verdicts": state["verdicts"] + [verdict.model_dump()],
        "answer": state["draft"] if verdict.action == "pass" else "",
    }
