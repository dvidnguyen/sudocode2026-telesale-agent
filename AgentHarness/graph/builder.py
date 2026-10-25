"""Read top to bottom to see the full request pipeline."""

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from AgentHarness.graph.context import TurnContext
from AgentHarness.graph.nodes.build_call_brief import build_call_brief
from AgentHarness.graph.nodes.fallback import fallback
from AgentHarness.graph.nodes.identify_customer import identify_customer
from AgentHarness.graph.nodes.input_guardrail import input_guardrail
from AgentHarness.graph.nodes.normalize import normalize
from AgentHarness.graph.nodes.orchestrator import orchestrator
from AgentHarness.graph.nodes.output_guardrail import output_guardrail
from AgentHarness.graph.nodes.repair_answer import repair_answer
from AgentHarness.graph.nodes.router import router
from AgentHarness.graph.nodes.write_memory import write_memory
from AgentHarness.graph.nodes.write_trace import write_trace
from AgentHarness.graph.observability import observed
from AgentHarness.graph.routing import after_guardrail
from AgentHarness.graph.state import HarnessState


def build_graph(checkpointer=None):
    checkpointer = checkpointer or InMemorySaver()
    graph = StateGraph(HarnessState, context_schema=TurnContext)
    steps = [
        normalize,
        input_guardrail,
        identify_customer,
        build_call_brief,
        router,
        orchestrator,
        output_guardrail,
    ]
    for node in [*steps, repair_answer, fallback, write_memory, write_trace]:
        graph.add_node(node.__name__, observed(node.__name__, node))
    graph.add_edge(START, "normalize")
    for current, following in zip(steps, steps[1:]):
        graph.add_edge(current.__name__, following.__name__)
    graph.add_conditional_edges(
        "output_guardrail",
        after_guardrail,
        ["write_memory", "repair_answer", "fallback"],
    )
    graph.add_edge("repair_answer", "output_guardrail")
    graph.add_edge("fallback", "write_memory")
    graph.add_edge("write_memory", "write_trace")
    graph.add_edge("write_trace", END)
    return graph.compile(checkpointer=checkpointer)
