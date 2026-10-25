"""Only sanitized, serializable business data belongs in checkpoint state."""

from operator import add
from typing import Annotated, Literal, TypedDict

from langchain.agents import AgentState
from langgraph.graph import MessagesState


class Evidence(TypedDict):
    name: str
    args: dict
    result: dict


class AgentTurnState(AgentState, total=False):
    """LangChain owns updates; parallel tools append through reducers."""

    evidence: Annotated[list[Evidence], add]
    rag_chunks: Annotated[list[dict], add]
    errors: Annotated[list[str], add]
    tool_rounds: int
    model_calls: int
    draft_had_pii: bool


class HarnessState(MessagesState, total=False):
    request_id: str
    session_id: str
    text: str
    customer: dict
    memory: dict
    call_brief: dict
    route: str
    tool_calls: list[Evidence]
    rag: dict
    draft: str
    answer: str
    repairs: int
    draft_had_pii: bool
    verdicts: list[dict]
    status: Literal["ok", "fallback"]
    writes: list[dict]
    errors: list[str]
    trace: dict
    tool_rounds: int
    model_calls: int


def new_turn(request_id: str, session_id: str) -> HarnessState:
    """Reset per-turn data. Omit messages so the checkpoint retains history."""
    return HarnessState(
        request_id=request_id,
        session_id=session_id,
        text="",
        customer={},
        memory={},
        call_brief={},
        route="unknown",
        tool_calls=[],
        rag={"chunks": []},
        draft="",
        answer="",
        repairs=0,
        draft_had_pii=False,
        verdicts=[],
        status="ok",
        writes=[],
        errors=[],
        trace={},
        tool_rounds=0,
        model_calls=0,
    )
