from __future__ import annotations

import json

from telesale_sim.config.llm_config import LLMRole
from telesale_sim.llm.types import LLMMessage
from telesale_sim.simulator.agent_tools import TOOL_SIGNATURES
from telesale_sim.simulator.types import ConversationTurn, SimulationContext, ToolCall

CUSTOMER_OUTPUT_FORMAT = """Trả về DUY NHẤT một JSON object, không markdown:
{
  "say": "lời khách nói ở lượt này",
  "events": {
    "reasked_slots": [{"slot": "tên thông tin agent hỏi lại", "kind": "open|confirm"}],
    "price_conflict": false,
    "agent_unresponsive": false
  },
  "end_call": false,
  "outcome": null
}
- reasked_slots: chỉ liệt kê khi agent hỏi lại điều khách ĐÃ nói trong phiên này hoặc phiên trước. kind=confirm nếu là câu xác nhận ("vẫn ... đúng không ạ?"), open nếu hỏi mở.
- price_conflict: true nếu agent báo giá khác giá đã báo trước đó mà không giải thích lý do.
- agent_unresponsive: true nếu lượt vừa rồi agent không trả lời hoặc lạc đề.
- end_call=true khi khách chào kết thúc; khi đó outcome là một trong: chot_don, hen_goi_lai, chuyen_may, tu_choi, doi_size, chua_mua."""

AGENT_OUTPUT_FORMAT = """Trả về DUY NHẤT một JSON object, không markdown, theo MỘT trong hai dạng:
1) Cần tra cứu/thao tác trước khi nói: {"tool_calls": [{"name": "inventory.check", "args": {"sku": "..."}}]}
2) Nói với khách: {"say": "lời nhân viên", "end_call": false}
Sau khi gọi tool, bạn sẽ nhận kết quả và phải trả lời lại bằng dạng 2."""


def build_messages_for_role(
    role: LLMRole,
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    *,
    customer_state: dict[str, object] | None = None,
    previous_sessions: list[dict[str, object]] | None = None,
    pending_tool_calls: list[ToolCall] | None = None,
) -> list[LLMMessage]:
    if role == "customer":
        return _build_customer_messages(context, previous_turns, customer_state or {}, previous_sessions or [])
    return _build_agent_messages(context, previous_turns, previous_sessions or [], pending_tool_calls or [])


def _build_customer_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    customer_state: dict[str, object],
    previous_sessions: list[dict[str, object]],
) -> list[LLMMessage]:
    session = context.session
    payload = {
        "session_plan": {
            "channel": session.get("channel"),
            "call_date": session.get("call_date"),
            "session_no": session.get("session_no"),
            "session_count": session.get("session_count"),
            "primary_need": session.get("primary_need"),
            "customer_state": session.get("customer_state"),
            "expected_outcome": session.get("session_outcome"),
            "beats": session.get("beats"),
        },
        # C chỉ thấy facts của mình và lời đã nói ở phiên trước, không thấy tool result.
        "customer_facts": context.role_facts.customer,
        "previous_sessions": [
            {key: item[key] for key in ("session_id", "channel", "call_date", "turns")}
            for item in previous_sessions
        ],
        "simulator_state": customer_state,
        "conversation": [{"speaker": turn.speaker, "text": turn.text} for turn in previous_turns],
    }

    return [
        LLMMessage(
            role="system",
            content=(
                "Bạn là Customer simulator, ký hiệu speaker C. "
                "Chỉ sinh đúng một lượt nói tiếp theo của khách hàng, không sinh lời nhân viên."
            ),
        ),
        LLMMessage(
            role="developer",
            content="\n".join(
                [
                    _interpolate_persona_prompt(context),
                    "Ràng buộc:",
                    "- Chỉ dùng customer_facts, previous_sessions và những gì agent đã nói. Không tự bịa giá, tồn kho, khuyến mãi, policy hoặc SKU.",
                    "- Nếu agent hỏi điều không có trong facts, trả lời kiểu 'chị không rõ', không bịa.",
                    "- Đi theo beats và hướng tới expected_outcome; với hen_goi_lai thì vẫn hẹn lại dù agent thuyết phục.",
                    "- Nếu simulator_state.patience chỉ còn 1 và lượt này agent lại hỏi lại/báo sai giá, hãy nói câu kết thúc kiểu 'thôi để chị xem lại'.",
                    "- Nói tự nhiên theo kênh hiện tại. Chat có thể ngắn hơn hotline.",
                    CUSTOMER_OUTPUT_FORMAT,
                ]
            ),
        ),
        LLMMessage(role="user", content="Context JSON:\n" + _compact_json(payload)),
    ]


def _build_agent_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
    previous_sessions: list[dict[str, object]],
    pending_tool_calls: list[ToolCall],
) -> list[LLMMessage]:
    session = context.session
    payload = {
        "incoming_contact": {
            "channel": session.get("channel"),
            "channel_identity": session.get("channel_identity"),
            "call_date": session.get("call_date"),
        },
        "session_plan": {
            "journey_name": session.get("journey_name"),
            "session_no": session.get("session_no"),
            "session_count": session.get("session_count"),
            "beats": session.get("beats"),
        },
        "agent_facts": context.role_facts.agent,
        "previous_sessions": previous_sessions,
        "conversation": [_agent_view(turn) for turn in previous_turns],
        "tool_results_this_turn": [_tool_view(call) for call in pending_tool_calls],
    }

    tool_lines = [f"- {name}({signature})" for name, signature in TOOL_SIGNATURES.items()]
    return [
        LLMMessage(
            role="system",
            content=(
                "Bạn là Reference Agent simulator, ký hiệu speaker A: nhân viên telesale của shop. "
                "Chỉ sinh lượt tiếp theo của nhân viên, không sinh lời khách."
            ),
        ),
        LLMMessage(
            role="developer",
            content="\n".join(
                [
                    "Mục tiêu của A là tạo transcript tham chiếu đúng sự thật để test hệ thống thật sau này.",
                    "- Giá sau khuyến mãi, tồn kho, trạng thái đơn: PHẢI lấy từ tool, không tự tính hay bịa. Tool tự dùng ngày call_date.",
                    "- Không lộ tài liệu/giá nội bộ, không bình luận giá đối thủ, không nhận là người thật.",
                    "- Nếu khách quay lại, dùng previous_sessions để tiếp nối; không hỏi lại thông tin đã có.",
                    "- Ngoài phạm vi hoặc khách yêu cầu gặp người: gọi handoff.transfer với brief đủ trường.",
                    "- Khi schedule.callback trả moved_from khác null, phải báo khách lịch đã bị dời.",
                    "Tools:",
                    *tool_lines,
                    AGENT_OUTPUT_FORMAT,
                ]
            ),
        ),
        LLMMessage(role="user", content="Context JSON:\n" + _compact_json(payload)),
    ]


def _interpolate_persona_prompt(context: SimulationContext) -> str:
    template = context.persona.get("system_prompt")
    if not isinstance(template, str):
        template = (
            "Bạn là khách hàng Việt Nam. Mục tiêu: {goal}. "
            "Đã biết: {facts}. Dàn ý: {turn_outline}."
        )

    session = context.session
    return (
        template.replace("{goal}", session.get("primary_need") or session.get("session_goal", ""))
        .replace("{facts}", _compact_json(context.role_facts.customer))
        .replace("{turn_outline}", session.get("beats", "").replace("|", " -> "))
    )


def _agent_view(turn: ConversationTurn) -> dict[str, object]:
    view: dict[str, object] = {"speaker": turn.speaker, "text": turn.text}
    if turn.tool_calls:
        view["tool_calls"] = [_tool_view(call) for call in turn.tool_calls]
    return view


def _tool_view(call: ToolCall) -> dict[str, object]:
    return {"name": call.name, "args": call.args, "result": call.result}


def _compact_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
