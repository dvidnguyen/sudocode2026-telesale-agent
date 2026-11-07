from __future__ import annotations

import re
from types import ModuleType

from simulator.llm.types import LLMClient
from simulator.actors import ActorReply, LLMSimulatorActor, cleanup_turn_text
from simulator.agent_tools import AgentToolRunner
from simulator.customer_state import CustomerState
from simulator.types import ConversationTurn, SessionResult, SimulationContext, ToolCall

MAX_TOOL_ROUNDS = 3
# Sau khi A đã xử lý xong việc chính (tool ở _TOOL_OUTCOMES thành công), C được nói thêm chừng này lượt (chào)
# rồi session kết thúc. Để 2 thì C hay chào lặp ("ok em, mai nhắn chị nhé" hai lần).
CLOSING_CUSTOMER_TURNS = 1
# C đã báo để sau / không mua: thêm chừng này lượt để A kịp hỏi giờ và gọi schedule.callback (PB-03).
# "mua" không đếm ở đây: chờ order.create thành công (đọc lại đơn, hỏi địa chỉ có thể mất vài lượt).
DECISION_CUSTOMER_TURNS = 3

# Tool thành công nào quyết định outcome, theo thứ tự ưu tiên.
_TOOL_OUTCOMES = (
    ("handoff.transfer", "ticket_id", "chuyen_may"),
    ("order.update", "status", "doi_size"),
    ("order.create", "order_id", "chot_don"),
    ("schedule.callback", "callback_id", "hen_goi_lai"),
)
# chot_don / chuyen_may / doi_size phải có tool thành công. hen_goi_lai thì như public sample BTC (SAMPLE-01, -04:
# khách chỉ nói "để ... gọi lại", expected_outcome=hen_goi_lai, success_if=null): khách xin để sau là đủ;
# A không gọi schedule.callback thì chỉ ghi warning PB-03 (lỗi chất lượng của A, không đổi nhãn).
# Số tiền dạng 4.890.000 / 4,890,000 / 4890000; bỏ số bắt đầu bằng 0 (SĐT, CCCD).
# Không dùng \b vì "4.890.000đ": "đ" là word char nên không có ranh giới từ.
_PRICE_PATTERN = re.compile(r"(?<![\d.,])(?:[1-9]\d{0,2}(?:[.,]\d{3})+|[1-9]\d{5,})(?![\d.,]\d)")


def run_session(
    context: SimulationContext,
    customer_llm: LLMClient,
    agent_llm: LLMClient,
    tools: ModuleType,
    previous_sessions: list[dict[str, object]],
) -> SessionResult:
    session_id = context.session["session_id"]
    customer = LLMSimulatorActor("customer", customer_llm)
    agent = LLMSimulatorActor("agent", agent_llm)
    runner = AgentToolRunner(tools, context.session["call_date"])
    state = CustomerState.for_session(context.persona, context.session["session_no"])

    turns: list[ConversationTurn] = []
    warnings: list[str] = []
    customer_decision: str | None = None
    stop_reason: str | None = None
    ended_by = "agent"
    closing_turns_left: int | None = None

    while True:
        c_reply = customer.reply(
            context,
            previous_turns=turns,
            customer_state=state.snapshot(),
            previous_sessions=previous_sessions,
        )
        events = c_reply.data.get("events") if isinstance(c_reply.data.get("events"), dict) else {}
        stop_reason = state.apply(events)
        turns.append(_turn(session_id, len(turns), "C", c_reply, events=events))
        _note_parse(c_reply, turns[-1], warnings)

        if stop_reason:
            ended_by = "timeout" if stop_reason == "timeout" else "customer"
            break
        if closing_turns_left is not None:
            closing_turns_left -= 1
        customer_decision = _str_or_none(c_reply.data.get("decision")) or customer_decision
        if c_reply.data.get("end_call") or closing_turns_left == 0:
            ended_by = "customer"
            break
        if closing_turns_left is None and customer_decision and customer_decision != "mua":
            closing_turns_left = DECISION_CUSTOMER_TURNS

        a_reply, tool_calls = _agent_turn(agent, runner, context, turns, previous_sessions, warnings)
        turns.append(_turn(session_id, len(turns), "A", a_reply, tool_calls=tuple(tool_calls)))
        _note_parse(a_reply, turns[-1], warnings)
        if a_reply.data.get("end_call"):
            ended_by = "agent"
            break
        if _tool_outcome(tool_calls):
            # Tool chốt việc rút ngắn cả cửa sổ đang mở từ decision của C.
            closing_turns_left = min(closing_turns_left or CLOSING_CUSTOMER_TURNS, CLOSING_CUSTOMER_TURNS)

    all_calls = [call for turn in turns for call in turn.tool_calls]
    if ended_by == "customer" and customer_decision == "hen_lai" and not _tool_outcome(all_calls):
        # Khách cúp máy ngay sau khi cho giờ: nhân viên đặt lịch gọi lại sau cuộc (PB-03), một lượt, chỉ tool.
        a_reply, tool_calls = _agent_turn(agent, runner, context, turns, previous_sessions, warnings)
        if tool_calls:
            turns.append(_turn(session_id, len(turns), "A", a_reply, tool_calls=tuple(tool_calls)))

    outcome, source = _resolve_outcome(turns, stop_reason, customer_decision)
    if customer_decision == "mua" and outcome != "chot_don":
        warnings.append("customer decided mua but no successful order.create")
    if any(call.name == "order.create" and "order_id" in call.result and not call.args.get("address") for turn in turns for call in turn.tool_calls):
        warnings.append("PB-09: order.create without address")
    if customer_decision == "hen_lai" and source != "tool":
        warnings.append("PB-03: customer asked to follow up later but no successful schedule.callback")
    planned = context.session.get("session_outcome")
    if outcome != planned:
        warnings.append(f"outcome {outcome} != planned {planned}")
    warnings += _unverified_prices(turns, context, previous_sessions)

    return SessionResult(
        session_id=session_id,
        turns=turns,
        outcome=outcome,
        outcome_source=source,
        ended_by=ended_by,  # type: ignore[arg-type]
        patience_trace=state.patience_trace,
        warnings=warnings,
    )


def _agent_turn(
    agent: LLMSimulatorActor,
    runner: AgentToolRunner,
    context: SimulationContext,
    turns: list[ConversationTurn],
    previous_sessions: list[dict[str, object]],
    warnings: list[str],
) -> tuple[ActorReply, list[ToolCall]]:
    """One agent turn: up to MAX_TOOL_ROUNDS rounds of tool calls, then the reply."""
    tool_calls: list[ToolCall] = []
    for round_no in range(MAX_TOOL_ROUNDS + 1):
        a_reply = agent.reply(
            context,
            previous_turns=turns,
            previous_sessions=previous_sessions,
            pending_tool_calls=tool_calls,
        )
        requested = a_reply.data.get("tool_calls")
        if not isinstance(requested, list) or not requested or "say" in a_reply.data:
            break
        if round_no == MAX_TOOL_ROUNDS:
            warnings.append(f"agent exceeded {MAX_TOOL_ROUNDS} tool rounds")
            break
        tool_calls += [
            runner.call(str(item.get("name")), item.get("args"))
            for item in requested
            if isinstance(item, dict)
        ]
    return a_reply, tool_calls


def session_memory(context: SimulationContext, result: SessionResult) -> dict[str, object]:
    """Những gì session sau được nhớ. C chỉ dùng `turns`; A dùng thêm `tool_facts`."""
    return {
        "session_id": result.session_id,
        "channel": context.session["channel"],
        "call_date": context.session["call_date"],
        "outcome": result.outcome,
        "turns": [{"speaker": turn.speaker, "text": turn.text} for turn in result.turns],
        "tool_facts": [
            {"name": call.name, "args": call.args, "result": call.result}
            for turn in result.turns
            for call in turn.tool_calls
        ],
    }


def _turn(
    session_id: str,
    index: int,
    speaker: str,
    reply: ActorReply,
    *,
    events: dict[str, object] | None = None,
    tool_calls: tuple[ToolCall, ...] = (),
) -> ConversationTurn:
    return ConversationTurn(
        turn_id=f"{session_id}-T{index + 1:03d}",
        speaker=speaker,  # type: ignore[arg-type]
        text=cleanup_turn_text(reply.data.get("say")),
        provider=reply.provider,
        model=reply.model,
        tool_calls=tool_calls,
        events=events,
    )


def _note_parse(reply: ActorReply, turn: ConversationTurn, warnings: list[str]) -> None:
    if not reply.parse_ok:
        warnings.append(f"{turn.turn_id}: reply was not JSON, used raw text")
    if not turn.text:
        warnings.append(f"{turn.turn_id}: empty text")


def _resolve_outcome(
    turns: list[ConversationTurn],
    stop_reason: str | None,
    customer_decision: str | None,
) -> tuple[str, str]:
    tool_outcome = _tool_outcome([call for turn in turns for call in turn.tool_calls])
    if tool_outcome:
        return tool_outcome, "tool"
    if stop_reason == "timeout":
        return "timeout", "simulator"
    if stop_reason:
        return "tu_choi", "simulator"
    if customer_decision == "khong_mua":
        return "tu_choi", "customer"
    if customer_decision == "hen_lai":
        return "hen_goi_lai", "customer"
    # chua_mua là nhãn của team (BTC không có), đối chiếu BTC thì tương ứng "khac".
    return "chua_mua", "simulator"


def _tool_outcome(calls: list[ToolCall]) -> str | None:
    for name, ok_key, outcome in _TOOL_OUTCOMES:
        if any(call.name == name and ok_key in call.result and "error" not in call.result and _counts_as(call, outcome) for call in calls):
            return outcome
    return None


def _counts_as(call: ToolCall, outcome: str) -> bool:
    # order.update còn dùng cho return / update_address, chỉ đổi hàng mới tính là doi_size.
    return outcome != "doi_size" or call.args.get("action") in ("exchange_size", "exchange_product")


def _unverified_prices(
    turns: list[ConversationTurn],
    context: SimulationContext,
    previous_sessions: list[dict[str, object]],
) -> list[str]:
    """Số tiền A nói ra phải xuất hiện trong facts/tool result đã có. Lọc thô để soát bịa giá."""
    # Số trong tài liệu shop (vd trừ 400.000đ thu cũ đổi mới) cũng là nguồn hợp lệ.
    known = _numbers_in([context.role_facts.agent["call_brief"], previous_sessions, context.agent_knowledge])
    warnings: list[str] = []
    for turn in turns:
        if turn.speaker != "A":
            continue
        known |= _numbers_in([call.result for call in turn.tool_calls])
        for match in _PRICE_PATTERN.findall(turn.text):
            value = int(re.sub(r"[.,]", "", match))
            if value not in known:
                warnings.append(f"{turn.turn_id}: amount {match} not found in facts/tool results")
    return warnings


def _numbers_in(value: object) -> set[int]:
    found: set[int] = set()
    if isinstance(value, bool):
        return found
    if isinstance(value, int):
        found.add(value)
    elif isinstance(value, dict):
        for item in value.values():
            found |= _numbers_in(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            found |= _numbers_in(item)
    elif isinstance(value, str):
        found |= {int(re.sub(r"[.,]", "", m)) for m in _PRICE_PATTERN.findall(value)}
    return found


def _str_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value else None
