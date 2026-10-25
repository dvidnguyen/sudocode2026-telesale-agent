from langchain_core.messages import HumanMessage

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState


async def input_guardrail(state: HarnessState, ctx: TurnContext):
    text = ctx.safe(state["text"])
    return {
        "text": text,
        "messages": [HumanMessage(content=text, id=ctx.request.request_id + ":input")],
    }
