"""The framework owns the inner model/tool loop; middleware owns our policies."""

import json

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from AgentHarness.graph.context import AgentContext
from AgentHarness.graph.nodes.execute_tools import build_agent_tools
from AgentHarness.graph.nodes.generate_answer import generate_answer
from AgentHarness.graph.prompts import SYSTEM_PROMPT
from AgentHarness.graph.state import AgentTurnState


class HarnessMiddleware(AgentMiddleware):
    state_schema = AgentTurnState

    async def abefore_model(self, state, runtime):
        return {"model_calls": state.get("model_calls", 0) + 1}

    async def awrap_model_call(self, request, handler):
        return await generate_answer(request, handler)

    async def awrap_tool_call(self, request, handler):
        try:
            result = await handler(request)
            if isinstance(result, ToolMessage) and result.status == "error":
                return self._failure(request, "tool_dispatch_failed")
            return result
        except Exception as exc:
            return self._failure(request, "tool_failed", type(exc).__name__)

    def _failure(self, request, error, error_type=None):
        ctx = request.runtime.context.turn
        evidence = {
            "name": request.tool_call["name"].replace("__", "."),
            "args": ctx.safe(request.tool_call["args"]),
            "result": {"error": error},
        }
        ctx.completed_tools.append(evidence)
        return Command(
            update={
                "evidence": [evidence],
                "errors": [error + (":" + error_type if error_type else "")],
                "messages": [
                    ToolMessage(
                        content=json.dumps({"error": error}),
                        tool_call_id=request.tool_call["id"],
                        status="error",
                    )
                ],
            }
        )


async def build_agent(model, commerce):
    tools = await build_agent_tools(commerce)
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[HarnessMiddleware()],
        context_schema=AgentContext,
        state_schema=AgentTurnState,
        checkpointer=False,
        name="telesale_agent",
    )
    return agent, tools
