"""LangChain tools executed by create_agent's ToolNode, with hidden runtime."""

import copy
import json

from langchain.tools import ToolRuntime
from langchain_core.messages import ToolMessage
from langchain_core.tools import StructuredTool
from langgraph.types import Command

from AgentHarness.graph.context import AgentContext
from AgentHarness.graph.observability import timed_stage
from AgentHarness.rag.models import RetrieveResult


def tool_handler(canonical_name):
    async def execute_tools(runtime: ToolRuntime[AgentContext], **arguments):
        ctx = runtime.context.turn
        state = runtime.context.state
        name = "retrieve" if canonical_name == "rag.retrieve" else "execute_tools"
        async with ctx.tool_lock, timed_stage(ctx, name):
            if canonical_name == "rag.retrieve":
                result = await ctx.deps.rag.retrieve(
                    arguments["query"], ctx.request.call_date.isoformat()
                )
                # Restricted/expired text must not be shown to the model either.
                result = RetrieveResult.model_validate(result).usable(
                    ctx.request.call_date
                )
                payload = ctx.safe(result.model_dump(mode="json"))
                return Command(
                    update={
                        "rag_chunks": payload["chunks"],
                        "messages": [
                            ToolMessage(
                                content=json.dumps(payload, ensure_ascii=False),
                                tool_call_id=runtime.tool_call_id,
                            ),
                        ],
                    }
                )
            result, args = await ctx.deps.executor.execute(
                canonical_name, arguments, state, ctx
            )
            safe_result = ctx.safe(result)
            evidence = {
                "name": canonical_name,
                "args": ctx.safe(args),
                "result": safe_result,
            }
            # Record synchronously before the batch commits. A stream event alone
            # can be lost if cancellation happens before its consumer reads it.
            ctx.completed_tools.append(evidence)
            return Command(
                update={
                    "evidence": [evidence],
                    "messages": [
                        ToolMessage(
                            content=json.dumps(safe_result, ensure_ascii=False),
                            tool_call_id=runtime.tool_call_id,
                        ),
                    ],
                }
            )

    return execute_tools


async def build_agent_tools(commerce):  # bọc handler + thêm RAG
    """Provider aliases are confined here. Trace always uses canonical BTC names."""
    specs = await commerce.list_tools()
    specs.append(
        {
            "name": "rag.retrieve",
            "description": "Tra chính sách/FAQ có nguồn và ngày hiệu lực.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
                "additionalProperties": False,
            },
        }
    )
    tools = []
    for spec in specs:
        schema = copy.deepcopy(spec["parameters"])
        for key in ("on", "customer_phone", "phone", "fb_id", "zalo_id"):
            schema.get("properties", {}).pop(key, None)
            if key in schema.get("required", []):
                schema["required"].remove(key)
        tools.append(
            StructuredTool.from_function(
                coroutine=tool_handler(spec["name"]),
                name=spec["name"].replace(".", "__"),
                description=spec["description"],
                args_schema=schema,
            )
        )
    return tools
