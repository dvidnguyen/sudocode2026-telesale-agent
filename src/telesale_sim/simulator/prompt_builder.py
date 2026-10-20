from __future__ import annotations

import json

from telesale_agent.config.llm_config import LLMRole
from telesale_agent.llm.types import LLMMessage
from telesale_agent.simulator.types import ConversationTurn, SimulationContext


def build_messages_for_role(
    role: LLMRole,
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
) -> list[LLMMessage]:
    if role == "customer":
        return _build_customer_messages(context, previous_turns)
    return _build_agent_messages(context, previous_turns)


def _build_customer_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
) -> list[LLMMessage]:
    persona_prompt = _interpolate_persona_prompt(context)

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
                    persona_prompt,
                    "Ràng buộc:",
                    "- Chỉ dùng facts được inject. Không bịa giá, tồn kho, khuyến mãi, policy hoặc SKU.",
                    "- Nói tự nhiên theo kênh hiện tại. Chat có thể ngắn hơn hotline.",
                    "- Nếu session audio_required=yes, vẫn sinh text chuẩn trước; spoken_text xử lý ở bước TTS/ASR sau.",
                    "- Output chỉ là nội dung khách nói, không prefix C:, không markdown.",
                ]
            ),
        ),
        LLMMessage(
            role="user",
            content=_render_turn_request("customer", context, previous_turns),
        ),
    ]


def _build_agent_messages(
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
) -> list[LLMMessage]:
    return [
        LLMMessage(
            role="system",
            content=(
                "Bạn là Reference Agent simulator, ký hiệu speaker A. "
                "Chỉ sinh đúng một lượt trả lời tiếp theo của nhân viên telesale, không sinh lời khách."
            ),
        ),
        LLMMessage(
            role="developer",
            content="\n".join(
                [
                    "Mục tiêu của A là tạo transcript tham chiếu để test hệ thống thật sau này.",
                    "A phải bám source facts/tool facts, không tự bịa giá, khuyến mãi, tồn kho hoặc chính sách.",
                    "A cần thể hiện memory continuity: nếu khách quay lại, đừng hỏi lại thông tin cũ không cần thiết.",
                    "A có thể nhắc sẽ kiểm tra/chuyển máy nếu ngoài phạm vi hoặc thiếu thông tin.",
                    "Output chỉ là nội dung nhân viên nói, không prefix A:, không markdown.",
                ]
            ),
        ),
        LLMMessage(
            role="user",
            content=_render_turn_request("agent", context, previous_turns),
        ),
    ]


def _interpolate_persona_prompt(context: SimulationContext) -> str:
    template = (
        context.persona.get("system_prompt")
        if isinstance(context.persona, dict)
        else None
    )
    if not isinstance(template, str):
        template = (
            "Bạn là khách hàng Việt Nam. Mục tiêu: {goal}. "
            "Đã biết: {facts}. Dàn ý: {turn_outline}."
        )

    session = context.session
    return (
        template.replace("{goal}", session.get("session_goal") or session.get("primary_need", ""))
        .replace("{facts}", _compact_json(context.generation_facts))
        .replace("{turn_outline}", session.get("beats", "").replace("|", " -> "))
    )


def _render_turn_request(
    role: LLMRole,
    context: SimulationContext,
    previous_turns: list[ConversationTurn],
) -> str:
    session = context.session
    next_speaker = "C" if role == "customer" else "A"

    payload = {
        "session_plan": {
            "session_id": session.get("session_id"),
            "session_no": session.get("session_no"),
            "session_count": session.get("session_count"),
            "channel": session.get("channel"),
            "region": session.get("region"),
            "journey_name": session.get("journey_name"),
            "from_state": session.get("from_state"),
            "to_state": session.get("to_state"),
            "primary_need": session.get("primary_need"),
            "session_goal": session.get("session_goal"),
            "session_role": session.get("session_role"),
            "expected_outcome": session.get("session_outcome"),
            "beats": session.get("beats"),
            "customer_state": session.get("customer_state"),
            "audio_required": session.get("audio_required"),
        },
        "customer": context.customer,
        "persona": context.persona,
        "target_product": context.product,
        "generation_facts": context.generation_facts,
        "journey_sessions": [
            {
                "session_id": row.get("session_id"),
                "session_no": row.get("session_no"),
                "channel": row.get("channel"),
                "session_goal": row.get("session_goal"),
                "session_outcome": row.get("session_outcome"),
                "customer_state": row.get("customer_state"),
            }
            for row in context.journey_sessions
        ],
        "previous_turns": [
            {"speaker": turn.speaker, "text": turn.text} for turn in previous_turns
        ],
    }

    return "\n".join(
        [
            f"Sinh lượt tiếp theo cho speaker {next_speaker}.",
            "Context JSON:",
            _compact_json(payload),
        ]
    )


def _compact_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2)
