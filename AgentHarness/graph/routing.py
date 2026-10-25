"""All outer conditional edges in one place."""

from AgentHarness.graph.state import HarnessState


def after_guardrail(state: HarnessState):
    if state["verdicts"][-1]["action"] == "pass":
        return "write_memory"
    return "repair_answer" if state["repairs"] == 0 else "fallback"
