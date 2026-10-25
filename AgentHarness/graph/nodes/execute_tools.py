"""LangChain tools executed by create_agent's ToolNode, with hidden runtime."""

import copy

from langchain.tools import ToolRuntime
from langchain_core.tools import StructuredTool

from AgentHarness.graph.context import AgentContext
from AgentHarness.graph.observability import timed_stage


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
                chunks = [
                    c
                    for c in result.get("chunks", [])
                    if not c.get("outdated") and not c.get("restricted")
                ]
                result = {**result, "chunks": chunks, "abstained": not chunks}
                ctx.rag_result["chunks"].extend(ctx.safe(chunks))
                ctx.rag_result["abstained"] = not ctx.rag_result["chunks"]
                return ctx.safe(result)
            result, args = await ctx.deps.executor.execute(
                canonical_name, arguments, state, ctx
            )
            safe_result = ctx.safe(result)
            ctx.evidence.append(
                {"name": canonical_name, "args": ctx.safe(args), "result": safe_result}
            )
            return safe_result

    return execute_tools


async def build_agent_tools(commerce): # bọc handler + thêm RAG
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
