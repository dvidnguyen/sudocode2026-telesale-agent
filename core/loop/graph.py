"""Graph wiring for one call: nodes, edges and checkpointer. No business logic here.

    START → perceive → [retrieve] → turn ─(tool_calls)→ tools → agent ─(tool_calls)→ tools ...
                                     turn / agent ─(no tool_calls)→ guard ─(ok)→ END
                                                                    guard ─(regenerate)→ agent

`perceive` masks PII in the customer turn; `retrieve` (only when a `retriever` is given) puts policy docs
for the turn in `docs`; `turn` identifies the speaker while drafting the first reply of the turn;
`agent` answers after tool results or a guard note; `guard` checks the final reply (core/loop/guard.py).

Schemas: state = `CallState` (checkpointed); runtime context = `CallContext` (not checkpointed).
Business systems are reached through MCP (`core/mcp`): `client` holds the sessions (`in_memory_client()`
when None); `tools`, `crm` and `brief_tools` default to that client's `mcp-catalog`.
Injectable: `model`, `tools`, `checkpointer`, `crm`, `decider`, `retriever`, `brief_tools`, `client`.
Agent model calls are retried (`AGENT_ATTEMPTS`): the provider sometimes returns 5xx or an empty response;
after the last attempt the node returns a fixed apology (`guard.FALLBACK_LLM`). A turn longer than `MAX_STEPS`
raises `GraphRecursionError` (`CallAgent.respond` turns it into the same apology). The Call Brief is built at
`start_call`, or in `turn` when the speaker becomes known mid-call.
"""

from __future__ import annotations

from collections.abc import Sequence

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.types import Checkpointer

from core.identity.decide import Decider, LLMDecider
from core.identity.model import CrmLookup
from core.loop.context import CallContext
from core.loop.knowledge import Retriever
from core.loop.llm import build_model
from core.loop.nodes import after_guard, make_agent, make_guard, make_perceive, make_retrieve, make_turn
from core.loop.state import CallState
from core.loop.tools import build_tools, in_memory_client
from core.mcp.client import MCPClient
from core.mcp.proxies import catalog_tools
from core.memory.brief import Tools

AGENT_ATTEMPTS = 3  # agent model calls per reply, including the first
MAX_STEPS = 40  # graph steps per turn (~15 tool rounds); LangGraph's default is 10007, so a tool loop never stops
ROUTES = {"tools": "tools", END: "guard"}  # tools_condition result → next node


def _require_reply(message: AIMessage) -> AIMessage:
    """Raise on an empty reply (no text, no tool call) so it is retried like a provider error."""
    if not message.text and not message.tool_calls:
        raise ValueError("empty model reply")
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
):
    client = client or (in_memory_client() if tools is None or crm is None or brief_tools is None else None)
    catalog = catalog_tools(client) if client else {}
    tools = list(tools) if tools is not None else build_tools(client, memory="memory" in client.servers())
    crm = crm or catalog["crm.get_customer"]
    brief_tools = brief_tools or catalog
    # Tag "reply": the customer-facing model calls, so `CallAgent.respond_stream` can pick their tokens out of
    # the graph's message stream (the identity decider runs in the same node without the tag).
    # The tag goes after bind_tools: bind_tools returns a new runnable and would drop it.
    llm = ((model or build_model()).bind_tools(tools).with_config(tags=["reply"])
           | RunnableLambda(_require_reply)).with_retry(stop_after_attempt=AGENT_ATTEMPTS)
    decider = decider or LLMDecider(factory=build_model)  # model built on first identify call

    builder = StateGraph(CallState, context_schema=CallContext)
    builder.add_node("perceive", make_perceive())
    builder.add_node("turn", make_turn(llm, crm, decider, brief_tools))
    builder.add_node("agent", make_agent(llm))
    builder.add_node("tools", ToolNode(tools))
    builder.add_node("guard", make_guard())
    builder.add_edge(START, "perceive")
    if retriever:
        builder.add_node("retrieve", make_retrieve(retriever))
        builder.add_edge("perceive", "retrieve")
        builder.add_edge("retrieve", "turn")
    else:
        builder.add_edge("perceive", "turn")
    builder.add_conditional_edges("turn", tools_condition, ROUTES)
    builder.add_conditional_edges("agent", tools_condition, ROUTES)
    builder.add_edge("tools", "agent")
    builder.add_conditional_edges("guard", after_guard, {"agent": "agent", END: END})
    return builder.compile(checkpointer=checkpointer).with_config(recursion_limit=MAX_STEPS)
