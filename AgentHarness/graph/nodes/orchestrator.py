"""Give the standard agent context, then collect its native state stream."""

import asyncio
import json

from langchain_core.messages import SystemMessage

from AgentHarness.graph.context import AgentContext, TurnContext
from AgentHarness.graph.nodes.generate_answer import FirstTokenTiming
from AgentHarness.graph.state import HarnessState
from AgentHarness.graph.utils import text_content
from AgentHarness.guardrails import FALLBACK


def _progress(latest: dict, completed: list[dict]) -> dict:
    evidence = list(latest.get("evidence", []))
    for call in completed:
        if call not in evidence:
            evidence.append(call)
    chunks = latest.get("rag_chunks", [])
    return {
        "tool_calls": evidence,
        "rag": {"chunks": chunks, "abstained": not chunks},
        "errors": latest.get("errors", []),
        "tool_rounds": latest.get("tool_rounds", 0),
        "model_calls": latest.get("model_calls", 0),
        "draft_had_pii": latest.get("draft_had_pii", False),
    }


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
    initial = {
        "messages": [
            SystemMessage(content=json.dumps(context, ensure_ascii=False)),
            *state["messages"][-17:],
        ],
        "evidence": [],
        "rag_chunks": [],
        "errors": [],
        "tool_rounds": 0,
        "model_calls": 0,
        "draft_had_pii": False,
    }
    latest = initial
    try:
        async for data in ctx.deps.agent.astream(
            initial,
            context=AgentContext(ctx, state),
            stream_mode="values",
            config={"recursion_limit": 40, "callbacks": [FirstTokenTiming(ctx)]},
        ):
            latest = data
        progress = _progress(latest, [])
        draft = ctx.session.force_readback or text_content(
            latest["messages"][-1].content
        )
        status = "fallback" if "tool_round_limit" in progress["errors"] else "ok"
    except asyncio.CancelledError:
        ctx.recovery_snapshot = _progress(latest, ctx.completed_tools)
        raise
    except Exception as exc:
        progress = _progress(latest, ctx.completed_tools)
        progress["errors"] = [*progress["errors"], "agent_failed:" + type(exc).__name__]
        draft, status = FALLBACK, "fallback"
    return {
        **progress,
        "tool_calls": state["tool_calls"] + progress["tool_calls"],
        "errors": state["errors"] + progress["errors"],
        "draft": draft,
        "status": status,
    }
