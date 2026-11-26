"""Graph wiring for one call: nodes, edges and checkpointer. No business logic here.

    START → perceive → [retrieve] → route → turn ─(tool_calls)→ [approve] → tools → agent ─(tool_calls)→ ...
                                     turn / agent ─(no tool_calls)→ guard ─(ok)→ END
                                                                    guard ─(regenerate)→ agent
                                                    approve ─(blocked)→ agent

The copilot graph (`copilot=True`, core/agent/copilot.py) has one more node, `confirm`, right before `tools`: a write
tool waits for a staff member there. The default graph does not have it.

`perceive` masks PII in the customer turn; `retrieve` (only when a `retriever` is given) puts policy docs
for the turn in `docs`; `turn` identifies the speaker while drafting the first reply of the turn;
`agent` answers after tool results or a guard note; `guard` checks the final reply (core/agent/guard.py);
`approve` (only when the judge's approve checkpoint is not off) asks Jev before order__create / handoff__transfer /
privacy__delete_data run (core/agent/judge).

Schemas: state = `CallState` (checkpointed); runtime context = `CallContext` (not checkpointed).
Business systems are reached through MCP (`core/mcp`): `client` holds the sessions (`in_memory_client()`
when None); `tools`, `crm` and `brief_tools` default to that client's `mcp-catalog`.
Injectable: `model`, `tools`, `checkpointer`, `crm`, `decider`, `retriever`, `brief_tools`, `client`, `judge`.
Agent model calls are retried (`AGENT_ATTEMPTS`): the provider sometimes returns 5xx or an empty response;
after the last attempt the node returns a fixed apology (`guard.FALLBACK_LLM`). A turn longer than `MAX_STEPS`
raises `GraphRecursionError` (`CallAgent.respond` turns it into the same apology). The Call Brief is built at
`start_call`, or in `turn` when the speaker becomes known mid-call.
"""

from __future__ import annotations

import json
from collections.abc import Sequence

import httpx
import openai
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.identity.decide import Decider, LLMDecider
from core.identity.model import CrmLookup
from core.agent.context import CallContext
from core.agent.copilot import after_confirm, make_confirm
from core.knowledge.retriever import Retriever, policy_search_tool
from core.llm.factory import build_model
from core.agent.router import tool_sets
from core.agent.judge import Judge
from core.agent.nodes import (FORCEABLE_TOOLS, after_approve, after_guard, make_agent, make_approve, make_guard, make_perceive, make_retrieve,
                             make_route, make_turn)
from core.agent.state import CallState
from core.agent.tools import build_tools, in_memory_client
from core.mcp.client import MCPClient
from core.mcp.proxies import catalog_tools
from core.memory.brief import Tools

AGENT_ATTEMPTS = 3  # agent model calls per reply, including the first
MAX_STEPS = 40  # graph steps per turn (~15 tool rounds); LangGraph's default is 10007, so a tool loop never stops
ROUTES = {"tools": "tools", END: "guard"}  # tools_condition result → next node
REPEAT_FAILURES = 2  # the same tool + args failed this many times in the turn → not run again (E7)
REPEATED = ("Đã gọi tool này với đúng tham số này {n} lần trong lượt và đều lỗi. Không gọi lại: trả lời khách thật "
            "là thao tác này em chưa làm được và ghi nhận yêu cầu.")


def _key(call: dict) -> tuple[str, str]:
    return call["name"], json.dumps(call.get("args") or {}, sort_keys=True, ensure_ascii=False)


def failures_this_turn(messages: list) -> dict[tuple[str, str], int]:
    """(tool, args) → failed results since the last customer message."""
    start = max((i for i, m in enumerate(messages) if isinstance(m, HumanMessage)), default=-1) + 1
    calls = {c["id"]: _key(c) for m in messages[start:] if isinstance(m, AIMessage) for c in m.tool_calls}
    out: dict[tuple[str, str], int] = {}
    for m in messages[start:]:
        if isinstance(m, ToolMessage) and m.tool_call_id in calls and '"error"' in str(m.content):
            out[calls[m.tool_call_id]] = out.get(calls[m.tool_call_id], 0) + 1
    return out


def _repeated(request) -> ToolMessage | None:
    n = failures_this_turn((request.state or {}).get("messages", [])).get(_key(request.tool_call), 0)
    if n < REPEAT_FAILURES:
        return None
    body = {"error": "repeated_failure", "detail": REPEATED.format(n=n)}
    return ToolMessage(json.dumps(body, ensure_ascii=False), tool_call_id=request.tool_call["id"],
                       name=request.tool_call["name"])


def stop_repeated(request, execute):
    """ToolNode wrapper: a call that already failed `REPEAT_FAILURES` times this turn is answered, not run."""
    return _repeated(request) or execute(request)


async def astop_repeated(request, execute):
    return _repeated(request) or await execute(request)


class EmptyReply(ValueError):
    """The model answered with no text and no tool call."""


# What a retry can fix: an empty reply and transient provider / network errors. A 4xx (bad parameter, bad key) fails
# at once: retrying it only adds seconds to the turn before the fixed apology (`nodes._invoke`).
RETRYABLE = (EmptyReply, openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError, httpx.TransportError)


def _require_reply(message: AIMessage) -> AIMessage:
    """Raise on an empty reply (no text, no tool call) so it is retried like a provider error."""
    if not message.text and not message.tool_calls:
        raise EmptyReply("empty model reply")
    return message


def build_graph(
    model: BaseChatModel | None = None,
    tools: Sequence[BaseTool] | None = None,
    checkpointer: Checkpointer = None,
    crm: CrmLookup | None = None,
    decider: Decider | None = None,
    retriever: Retriever | None = None,
    brief_tools: Tools | None = None,
    client: MCPClient | None = None,
    judge: Judge | None = None,
    copilot: bool = False,
):
    client = client or (in_memory_client() if tools is None or crm is None or brief_tools is None else None)
    catalog = catalog_tools(client) if client else {}
    tools = list(tools) if tools is not None else build_tools(client, memory="memory" in client.servers())
    if retriever and not any(t.name == "policy__search" for t in tools):
        tools.append(policy_search_tool(retriever))  # the agent can search the policy docs itself (RAG on only)
    crm = crm or catalog["crm.get_customer"]
    brief_tools = brief_tools or catalog
    # Tag "reply": the customer-facing model calls, so `CallAgent.respond_stream` can pick their tokens out of
    # the graph's message stream (the identity decider runs in the same node without the tag).
    # The tag goes after bind_tools: bind_tools returns a new runnable and would drop it.
    base = model or build_model()
    by_name = {t.name: t for t in tools}

    def named(model):  # LangSmith shows "reply_model" (retries) → "reply_try" (model + empty check), not RunnableSequence
        attempt = model | RunnableLambda(_require_reply)
        attempt.name = "reply_try"  # with_config(run_name=…) is lost inside with_retry
        return attempt.with_retry(stop_after_attempt=AGENT_ATTEMPTS, retry_if_exception_type=RETRYABLE).with_config(run_name="reply_model")

    def bound(names: tuple[str, ...]):
        subset = [by_name[n] for n in names if n in by_name] or tools
        return named(base.bind_tools(subset).with_config(tags=["reply"]))

    # One model binding per route (core/agent/router.py): the turn only carries the tool schemas it can use.
    llm = {intent: bound(names) for intent, names in tool_sets().items()}
    for name in FORCEABLE_TOOLS:  # guard regeneration after a booking claimed without the tool (nodes.make_guard)
        if name in by_name:
            llm[f"force:{name}"] = named(base.bind_tools([by_name[name]], tool_choice=name).with_config(tags=["reply"]))
    decider = decider or LLMDecider(factory=build_model)  # model built on first identify call

    builder = StateGraph(CallState, context_schema=CallContext)
    builder.add_node("perceive", make_perceive())
    builder.add_node("route", make_route())
    builder.add_node("turn", make_turn(llm, crm, decider, brief_tools))
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools, wrap_tool_call=stop_repeated, awrap_tool_call=astop_repeated))
    builder.add_node("guard", make_guard(judge=judge if judge and judge.enabled else None))
    builder.add_edge(START, "perceive")
    if retriever:
        builder.add_node("retrieve", make_retrieve(retriever))
        builder.add_edge("perceive", "retrieve")
        builder.add_edge("retrieve", "route")
    else:
        builder.add_edge("perceive", "route")
    builder.add_edge("route", "turn")
    run_tools = "confirm" if copilot else "tools"
    routes = {**ROUTES, "tools": run_tools}
    if copilot:
        builder.add_node("confirm", make_confirm())
        builder.add_conditional_edges("confirm", after_confirm, {"tools": "tools", "agent": "agent"})
    if judge and judge.approve_enabled:  # guard layer 2 checkpoint B sits between the model and the tools
        builder.add_node("approve", make_approve(judge))
        builder.add_conditional_edges("approve", after_approve, {"tools": run_tools, "agent": "agent", END: END})
        routes = {**routes, "tools": "approve"}
    builder.add_conditional_edges("turn", tools_condition, routes)
    builder.add_conditional_edges("agent", tools_condition, routes)
    builder.add_edge("tools", "agent")
    builder.add_conditional_edges("guard", after_guard, {"agent": "agent", END: END})
    return builder.compile(checkpointer=checkpointer).with_config(recursion_limit=MAX_STEPS)
