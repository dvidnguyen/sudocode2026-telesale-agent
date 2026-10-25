from __future__ import annotations

import json
from time import perf_counter

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.state import HarnessState
from AgentHarness.guardrails import extract_claims, extract_questions


async def write_trace(state: HarnessState, ctx: TurnContext):
    elapsed = int((perf_counter() - ctx.started) * 1000)
    prior = state.get("memory", {}).get("facts", {})
    answer = state["answer"]
    meaningful = (
        answer
        + " "
        + json.dumps([c["args"] for c in state["tool_calls"]], ensure_ascii=False)
    )
    facts_used = [
        key
        for key, fact in prior.items()
        if str(fact["value"]).lower() in meaningful.lower()
    ]
    trace = {
        "run_id": ctx.deps.run_id,
        "config": ctx.request.config,
        "scenario_id": ctx.request.scenario_id,
        "call": ctx.request.call,
        "turn": ctx.session.turn,
        "customer_text": state["text"],
        "agent_text": answer,
        "questions": extract_questions(answer),
        "claims": extract_claims(answer),
        "facts_used": facts_used,
        "tool_calls": state["tool_calls"],
        "latency": {"ttft_ms": elapsed, "total_ms": elapsed},
        "memory_writes": state.get("writes", []),
        "customer_input_mode": ctx.request.input_mode,
    }
    if ctx.session.turn == 1 and ctx.request.call != "call_1":
        trace["call_brief_latency_ms"] = state["call_brief"]["latency_ms"]
    return {"trace": trace}
