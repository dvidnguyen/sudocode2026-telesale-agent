from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from AgentHarness.agent import build_agent
from AgentHarness.guardrails import check_output, mask_input
from AgentHarness.memory import long_term_memory
from AgentHarness.normalize import normalize
from AgentHarness.tools import build_tools
from AgentHarness.trace import make_trace


def append(left: list, right: list | None) -> list:
    """Gộp hai list state."""
    return left + (right or [])


class HarnessState(TypedDict, total=False):
    messages: Annotated[list, add_messages]  # Lịch sử hội thoại ngắn hạn.
    request: dict  # Request gốc của client.
    normalized_text: str  # Text đã chuẩn hóa.
    safe_text: str  # Text đã che PII.
    customer: dict  # Thông tin nhận diện khách.
    call_brief: dict  # Tóm tắt context cho agent.
    route: str  # Nhánh xử lý được chọn.
    answer: str  # Câu trả lời hiện tại.
    guardrail: dict  # Kết quả kiểm tra câu trả lời.
    tool_results: Annotated[list[dict], append]  # Kết quả tool trong lượt này.
    trace: dict  # Thông tin đo lường và debug của lượt chạy.


def normalize_node(state: HarnessState) -> dict:
    """Chuẩn hóa request text."""
    return {"normalized_text": normalize(state["request"]["text"])}


def input_guardrail_node(state: HarnessState) -> dict:
    """Che PII trước khi xử lý tiếp."""
    return {"safe_text": mask_input(state["normalized_text"])}


def identify_customer_node(state: HarnessState) -> dict:
    """Nhận diện khách từ channel metadata."""
    request = state["request"]
    phone = request.get("phone", "")
    profile = long_term_memory.find_by_phone(phone) if phone else None
    return {
        "customer": {
            "channel": request.get("channel", "unknown"),
            "identity": profile["customer_id"]
            if profile
            else request.get("customer_id")
            or request.get("channel_identity", "unknown"),
            "phone": phone,
            "found": bool(profile),
        }
    }


def call_brief_node(state: HarnessState) -> dict:
    """Tạo Call Brief mock."""
    profile = long_term_memory.read(state["customer"]["identity"])
    return {
        "call_brief": {
            "is_returning": len(state.get("messages", [])) > 0,
            "previous_messages": len(state.get("messages", [])),
            "profile": profile,
            "summary": "Mock Call Brief cho MVP",
        }
    }


def router_node(state: HarnessState) -> dict:
    """Chọn route bằng luật đơn giản."""
    text = state["safe_text"]
    if re.search(r"giá|bao nhiêu|khuyến mãi", text):
        route = "pricing"
    elif re.search(r"chính sách|bảo hành|đổi trả|ship|cod", text):
        route = "policy"
    elif re.search(r"đặt|mua|lên đơn", text):
        route = "order"
    else:
        route = "general"
    return {"route": route}


_agent = None


def agent_node(state: HarnessState) -> dict:
    """Gọi DeepSeek agent để trả lời và dùng BTC tools khi cần."""
    global _agent
    if _agent is None:
        _agent = build_agent(tools=build_tools())
    profile = state["call_brief"].get("profile", {})
    identity_hint = (
        f"Đã nhận diện khách: tên {profile.get('name')}, xưng hô {profile.get('honorific')}. "
        "Nếu khách chào hỏi, phải chào đúng tên và tiếp tục context cũ."
        if profile.get("name")
        else "Chưa nhận diện được profile khách hàng."
    )
    result = _agent.invoke(
        {
            "messages": [
                {
                    "role": "system",
                    "content": (
                        f"Route hiện tại: {state['route']}. "
                        f"Call Brief: {state['call_brief']}. {identity_hint}"
                    ),
                },
                *state.get("messages", []),
                {"role": "user", "content": state["safe_text"]},
            ]
        }
    )
    message = result["messages"][-1]
    return {"answer": str(message.content), "tool_results": []}

def output_guardrail_node(state: HarnessState) -> dict:
    """Kiểm tra PII trong câu trả lời."""
    answer = state["answer"]
    verdict = check_output(answer)
    if verdict["status"] == "fail":
        return {"guardrail": verdict, "answer": "Em chưa thể trả lời vì cần kiểm tra lại thông tin ạ."}
    return {"guardrail": verdict}

def write_memory_node(state: HarnessState) -> dict:
    """Thêm lượt chat vào short-term memory."""
    return {
        "messages": [
            HumanMessage(content=state["safe_text"]),
            AIMessage(content=state["answer"]),
        ]
    }


def write_trace_node(state: HarnessState) -> dict:
    """Ghi trace cho lượt chạy."""
    return {"trace": make_trace(state)}


def build_graph():
    """Tạo và compile workflow LangGraph."""
    builder = StateGraph(HarnessState)
    for node in (
        normalize_node,
        input_guardrail_node,
        identify_customer_node,
        call_brief_node,
        router_node,
        agent_node,
        output_guardrail_node,
        write_memory_node,
        write_trace_node,
    ):
        builder.add_node(node.__name__, node)

    builder.add_edge(START, "normalize_node")
    builder.add_edge("normalize_node", "input_guardrail_node")
    builder.add_edge("input_guardrail_node", "identify_customer_node")
    builder.add_edge("identify_customer_node", "call_brief_node")
    builder.add_edge("call_brief_node", "router_node")
    builder.add_edge("router_node", "agent_node")
    builder.add_edge("agent_node", "output_guardrail_node")
    builder.add_edge("output_guardrail_node", "write_memory_node")
    builder.add_edge("write_memory_node", "write_trace_node")
    builder.add_edge("write_trace_node", END)

    db_path = Path(__file__).parent / "data" / "short_term_memory.sqlite"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(db_path), check_same_thread=False)
    checkpointer = SqliteSaver(connection)
    checkpointer.setup()
    return builder.compile(
        checkpointer=checkpointer
    )


graph = build_graph()
