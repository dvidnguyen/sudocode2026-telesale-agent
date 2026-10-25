"""Supply the right context to the standard LangChain agent."""

import json

from langchain_core.messages import SystemMessage

from AgentHarness.graph.context import AgentContext, TurnContext
from AgentHarness.graph.nodes.generate_answer import FirstTokenTiming
from AgentHarness.graph.state import HarnessState
from AgentHarness.graph.utils import text_content
from AgentHarness.guardrails import FALLBACK


async def orchestrator(state: HarnessState, ctx: TurnContext):
    if state["customer"].get("ambiguous"):
        return {"draft": "Anh/chị cho em xác nhận tên người đang liên hệ được không ạ?"}
    context = {
        "channel": ctx.request.channel,
        "on": ctx.request.call_date.isoformat(),
        "call_brief": state["call_brief"],
        "route": state["route"],
        "memory": state["memory"],
        "freshness": state["tool_calls"],
    }
    messages = [
        SystemMessage(content=json.dumps(context, ensure_ascii=False)),
        *state["messages"][-17:],
    ]
    try:
        result = await ctx.deps.agent.ainvoke(
            {"messages": messages},
            context=AgentContext(ctx, state),
            config={"recursion_limit": 30, "callbacks": [FirstTokenTiming(ctx)]},
        )
        draft = ctx.session.force_readback or text_content(
            result["messages"][-1].content
        )
        return {
            "draft": draft,
            "draft_had_pii": ctx.draft_had_pii,
            "tool_calls": state["tool_calls"] + ctx.evidence,
            "rag": ctx.rag_result,
            "errors": state["errors"] + ctx.agent_errors,
            "status": "fallback" if "tool_round_limit" in ctx.agent_errors else "ok",
        }
    except Exception as exc:
        return {
            "draft": FALLBACK,
            "status": "fallback",
            "tool_calls": state["tool_calls"] + ctx.evidence,
            "rag": ctx.rag_result,
            "errors": state["errors"]
            + ctx.agent_errors
            + ["agent_failed:" + type(exc).__name__],
        }
