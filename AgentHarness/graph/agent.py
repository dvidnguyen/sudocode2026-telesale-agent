"""The framework owns the inner model/tool loop; middleware owns our policies."""

import json

from langchain.agents import create_agent
from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

from AgentHarness.graph.context import AgentContext
from AgentHarness.graph.nodes.execute_tools import build_agent_tools
from AgentHarness.graph.nodes.generate_answer import generate_answer
from AgentHarness.graph.prompts import SYSTEM_PROMPT


class HarnessMiddleware(AgentMiddleware):
    async def awrap_model_call(self, request, handler):
        return await generate_answer(request, handler)

    async def awrap_tool_call(self, request, handler):
        ctx = request.runtime.context.turn
        try:
            result = await handler(request)
            if isinstance(result, ToolMessage) and result.status == "error":
                ctx.evidence.append(
                    {
                        "name": request.tool_call["name"].replace("__", "."),
                        "args": ctx.safe(request.tool_call["args"]),
                        "result": {"error": "tool_dispatch_failed"},
                    }
                )
                return result.model_copy(
                    update={"content": json.dumps({"error": "tool_dispatch_failed"})}
                )
            return result
        except Exception as exc:
            ctx.agent_errors.append("tool_failed:" + type(exc).__name__)
            ctx.evidence.append(
                {
                    "name": request.tool_call["name"].replace("__", "."),
                    "args": ctx.safe(request.tool_call["args"]),
                    "result": {"error": "tool_failed"},
                }
            )
            return ToolMessage(
                content=json.dumps({"error": "tool_failed"}),
                tool_call_id=request.tool_call["id"],
                status="error",
            )


async def build_agent(model, commerce):
    tools = await build_agent_tools(commerce)
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[HarnessMiddleware()],
        context_schema=AgentContext,
        checkpointer=False,
        name="telesale_agent",
    )
    return agent, tools
