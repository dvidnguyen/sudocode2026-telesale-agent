from __future__ import annotations

import json
import re
from types import ModuleType

from simulator.llm.types import LLMClient
from simulator.actors import ActorReply, LLMSimulatorActor, cleanup_turn_text
from simulator.agent_tools import AgentToolRunner
from simulator.customer_state import CustomerState
from simulator.dialogue_rules import COMPLAINING_PERSONAS, is_repeat, leave_outcome, say_clock_times
from simulator.role_inputs import HUNG_UP_DETAIL, REPEAT_NOTE, guard_error
from simulator.order_rules import (HANDOFF_CUES, PRICE_RX, Catalog, amounts_by_product, basket_matches, checked_skus,
                                   customer_text, last_agent_text, misattributed_prices, order_lines, order_not_ready,
                                   quoted_products, read_back_total, stale_amounts, stock_checked, unbacked_claims,
                                   SKU_RX, spoken_amounts, update_key, wrong_total)
from simulator.types import ConversationTurn, SessionResult, SimulationContext, ToolCall

MAX_TOOL_ROUNDS = 3


class GenerationError(RuntimeError):
    """The simulator cannot produce a valid session (the journey fails and is regenerated, nothing is written)."""

# Sau khi A đã xử lý xong việc chính (tool ở _TOOL_OUTCOMES thành công), C được nói thêm chừng này lượt (chào)
# rồi session kết thúc. Để 2 thì C hay chào lặp ("ok em, mai nhắn chị nhé" hai lần).
CLOSING_CUSTOMER_TURNS = 1
# Customer events that react to the agent; reset on the customer's turns before the agent has spoken.
NO_AGENT_YET = {"reasked_slots": [], "price_conflict": False, "agent_unresponsive": False}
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
_PRICE_PATTERN = PRICE_RX  # amounts in agent text (simulator.order_rules)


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
    answer_granted = False  # the agent's last word was a question: the customer answers it once (S094)

    customer_repeats = 0
    repeats_allowed = 1 if context.persona.get("persona_id") in COMPLAINING_PERSONAS else 0
    while True:
        c_reply = customer.reply(
            context,
            previous_turns=turns,
            customer_state=state.snapshot(),
            previous_sessions=previous_sessions,
        )
        if is_repeat(str(c_reply.data.get("say") or ""), [t.text for t in turns if t.speaker == "C" and t.text]):
            customer_repeats += 1
            if customer_repeats > repeats_allowed:
                warnings.append("blocked customer turn repeating an earlier turn")
                c_reply = customer.reply(
                    context,
                    previous_turns=turns,
                    customer_state={**state.snapshot(), "note": REPEAT_NOTE},
                    previous_sessions=previous_sessions,
                )
        events = c_reply.data.get("events") if isinstance(c_reply.data.get("events"), dict) else {}
        if not any(t.speaker == "A" for t in turns):
            events = {**events, **NO_AGENT_YET}  # the agent has not spoken: nothing it said can cost patience
        stop_reason = state.apply(events)
        turns.append(_turn(session_id, len(turns), "C", c_reply, events=events))
        _note_parse(c_reply, turns[-1], warnings)

        if stop_reason:
            ended_by = "timeout" if stop_reason == "timeout" else "customer"
            break
        if closing_turns_left is not None:
            closing_turns_left -= 1
        customer_decision = _str_or_none(c_reply.data.get("decision")) or customer_decision
        ordered = any(c.name == "order.create" and "order_id" in c.result for t in turns for c in t.tool_calls)
        if _str_or_none(c_reply.data.get("decision")) == "mua" and not ordered:
            closing_turns_left = None  # the customer reopens to buy (e.g. right after a callback was booked): go on
        if c_reply.data.get("end_call"):
            ended_by = "customer"
            break
        # Window used up but the customer did not say goodbye (often a last question): the agent answers once more.
        last_word = closing_turns_left == 0
        if closing_turns_left is None and customer_decision and customer_decision != "mua":
            closing_turns_left = DECISION_CUSTOMER_TURNS

        a_reply, tool_calls = _agent_turn(agent, runner, context, turns, previous_sessions, warnings)
        turns.append(_turn(session_id, len(turns), "A", a_reply, tool_calls=tuple(tool_calls)))
        _note_parse(a_reply, turns[-1], warnings)
        if a_reply.data.get("end_call"):
            ended_by = "agent"
            break
        if last_word:
            if (turns[-1].text or "").rstrip().endswith("?") and not answer_granted:
                answer_granted, closing_turns_left = True, 1
                continue
            ended_by = "customer"
            break
        if _tool_outcome(tool_calls):
            # Tool chốt việc rút ngắn cả cửa sổ đang mở từ decision của C.
            closing_turns_left = min(closing_turns_left or CLOSING_CUSTOMER_TURNS, CLOSING_CUSTOMER_TURNS)

    all_calls = [call for turn in turns for call in turn.tool_calls]
    after_hang_up = HUNG_UP_DETAIL  # role_inputs: what A is told after the customer hangs up
    if ended_by == "customer" and customer_decision in after_hang_up and not _decision_done(customer_decision, all_calls):
        hung_up = ToolCall(name="system.check", args={}, result={"note": "customer_hung_up",
                                                                  "detail": after_hang_up[customer_decision]})
        a_reply, tool_calls = _agent_turn(agent, runner, context, turns, previous_sessions, warnings, notes=[hung_up])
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
    notes: list[ToolCall] | None = None,
) -> tuple[ActorReply, list[ToolCall]]:
    """One agent turn: up to MAX_TOOL_ROUNDS rounds of tool calls, then the reply.

    `order.create` before a read-back the customer agreed to, a price from an earlier session said before that
    product is quoted again in this one, another product's price said for a named product, a total that is no sum of
    this session's quotes, and a reply announcing an order / change / callback before its tool succeeded, are sent back to
    the agent as errors (HD-01, HD-02) and kept out of the transcript.
    """
    tool_calls: list[ToolCall] = []  # what the transcript keeps
    seen: list[ToolCall] = list(notes or [])  # what the agent sees this turn: notes, blocked calls included
    stale_pool = _numbers_in([previous_sessions, context.role_facts.agent["call_brief"]]) - _numbers_in(context.agent_knowledge)
    catalog = Catalog(getattr(runner.tools, "PRODUCTS", []))
    earlier_calls = [f for s in previous_sessions for f in s.get("tool_facts", [])]
    stale_skus = amounts_by_product(earlier_calls, catalog)
    stale_checked = claim_checked = basket_checked = binding_checked = total_checked = repeat_checked = False
    words_checked = sku_checked = False
    for round_no in range(MAX_TOOL_ROUNDS + 1):
        a_reply = agent.reply(
            context,
            previous_turns=turns,
            previous_sessions=previous_sessions,
            pending_tool_calls=seen,
        )
        requested = a_reply.data.get("tool_calls")
        if not isinstance(requested, list) or not requested or "say" in a_reply.data:
            session_calls = [c for t in turns for c in t.tool_calls] + tool_calls
            quoted = quoted_products(session_calls, catalog)
            any_quote = any(c.name == "pricing.get_quote" and "error" not in c.result for c in session_calls)
            say = str(a_reply.data.get("say") or "")
            stale = stale_amounts(say, stale_pool, any_quote, stale_skus, quoted)
            if stale and not stale_checked and round_no < MAX_TOOL_ROUNDS:
                stale_checked = True
                warnings.append(f"blocked stale price {stale} (product not quoted again this session)")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('stale_price', amounts=stale)))
                continue
            wrong = misattributed_prices(say, catalog, earlier_calls + session_calls)
            if wrong and not binding_checked and round_no < MAX_TOOL_ROUNDS:
                binding_checked = True
                warnings.append(f"blocked price said for the wrong product {wrong}")
                pairs = [{"product": name, "amount_vnd": value} for name, value in wrong]
                seen.append(ToolCall(name="system.check", args={}, result=guard_error("wrong_product_price", pairs=pairs)))
                continue
            total = wrong_total(say, session_calls)
            if total and not total_checked and round_no < MAX_TOOL_ROUNDS:
                total_checked = True
                warnings.append(f"blocked total {total} (no sum of this session's quotes)")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('wrong_total', total_vnd=total)))
                continue
            done = {c.name for t in turns for c in t.tool_calls if "error" not in c.result} | \
                   {c.name for c in tool_calls if "error" not in c.result}
            claimed = unbacked_claims(say, done)
            if claimed and not claim_checked and round_no < MAX_TOOL_ROUNDS:
                claim_checked = True
                warnings.append(f"blocked done-claim before {claimed}")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('claimed_before_tool', tools=claimed)))
                continue
            short = _basket_short(last_agent_text(turns), tool_calls)
            if short and not basket_checked and round_no < MAX_TOOL_ROUNDS:
                basket_checked = True
                warnings.append(f"blocked reply with basket short {short}")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('basket_incomplete', **short)))
                continue
            codes = SKU_RX.findall(say)
            if codes and not sku_checked and round_no < MAX_TOOL_ROUNDS:
                sku_checked = True
                warnings.append(f"blocked SKU code said to the customer {codes}")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('sku_spoken', codes=codes)))
                continue
            heard = "\n".join([customer_text(turns), *(customer_text(s.get("turns", [])) for s in previous_sessions)])
            in_words = spoken_amounts(say, heard)
            if in_words and not words_checked and round_no < MAX_TOOL_ROUNDS:
                words_checked = True
                warnings.append(f"blocked amount written in words {in_words}")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('amount_in_words', amounts=in_words)))
                continue
            earlier = [t.text for t in turns if t.speaker == "A" and t.text]
            if say and not repeat_checked and round_no < MAX_TOOL_ROUNDS and is_repeat(say, earlier):
                repeat_checked = True
                warnings.append("blocked agent reply repeating an earlier turn")
                seen.append(ToolCall(name="system.check", args={}, result=guard_error('repeated_reply')))
                continue
            break
        if round_no == MAX_TOOL_ROUNDS:
            if not notes:  # a turn the customer hears must have words: fail the journey, do not write an empty turn
                raise GenerationError(f"{context.session['session_id']}: agent still calling tools after "
                                      f"{MAX_TOOL_ROUNDS} rounds ({', '.join(warnings[-3:])})")
            warnings.append(f"agent exceeded {MAX_TOOL_ROUNDS} tool rounds")
            break
        known = "\n".join([customer_text(turns), *(customer_text(s.get("turns", [])) for s in previous_sessions),
                           json.dumps(context.role_facts.agent["call_brief"], ensure_ascii=False)])
        # SKU -> order_id ordered in an earlier call of this journey. A customer buying the same product again is
        # not in any journey, so a second order for it is a duplicate.
        ordered = {line.get("sku"): f["result"]["order_id"] for s in previous_sessions for f in s.get("tool_facts", [])
                   if f["name"] == "order.create" and "order_id" in f["result"] for line in order_lines(f["args"])}
        updated = {update_key(f["args"]) for s in previous_sessions for f in s.get("tool_facts", [])
                   if f["name"] == "order.update" and "error" not in f["result"]} | \
                  {update_key(c.args) for t in turns for c in t.tool_calls if c.name == "order.update" and "error" not in c.result}
        for item in requested:
            if not isinstance(item, dict):
                continue
            name, args = str(item.get("name")), item.get("args") if isinstance(item.get("args"), dict) else {}
            if name == "order.update" and update_key(args) in updated:
                warnings.append(f"blocked repeated order.update {update_key(args)}")
                seen.append(ToolCall(name=name, args=args, result=guard_error('already_done')))
                continue
            if name == "handoff.transfer" and context.session.get("journey_type") != "can_chuyen_may" \
                    and not HANDOFF_CUES.search(known):
                warnings.append("blocked handoff.transfer: no medical / ask-for-person cue")
                seen.append(ToolCall(name=name, args=args, result=guard_error('not_needed')))
                continue
            done = next((c for c in [*(c for t in turns for c in t.tool_calls), *tool_calls]
                         if c.name == name == "schedule.callback" and "error" not in c.result
                         and c.args.get("callback_at") == args.get("callback_at")), None)
            if done:
                warnings.append(f"blocked repeated schedule.callback {args.get('callback_at')}")
                seen.append(ToolCall(name=name, args=args, result=guard_error('already_booked', callback_id=done.result.get("callback_id"))))
                continue
            again = [line.get("sku") for line in order_lines(args) if line.get("sku") in ordered] \
                if name == "order.create" else []
            if again:
                warnings.append(f"blocked duplicate order.create {', '.join(map(str, again))}")
                seen.append(ToolCall(name=name, args=args, result=guard_error("already_ordered", order_id=ordered[again[0]])))
                continue
            checked = checked_skus(turns) | stock_checked(tool_calls)  # earlier turns, or earlier in this turn
            missing = order_not_ready(args, last_agent_text(turns), known, checked) if name == "order.create" else []
            if missing:
                warnings.append(f"blocked order.create: {', '.join(missing)}")
                seen.append(ToolCall(name=name, args=args, result=guard_error('not_ready', missing=missing)))
                continue
            call = runner.call(name, args)
            tool_calls.append(call)
            seen.append(call)
        if any(n.result.get("note") == "customer_hung_up" for n in notes or []) and _tool_outcome(tool_calls):
            break  # after the hang-up the agent only books / orders once; nobody is left to talk to
        short = _basket_short(last_agent_text(turns), tool_calls)
        if short:
            seen.append(ToolCall(name="system.check", args={}, result=guard_error("basket_incomplete", **short)))
    return a_reply, tool_calls


def _basket_short(read_back: str, calls: list[ToolCall]) -> dict | None:
    """Totals when the orders created this turn add up to less than the total read back (HD-06)."""
    said = read_back_total(read_back)
    done = sum(c.result.get("total_vnd", 0) for c in calls if c.name == "order.create" and "order_id" in c.result)
    return {"read_back_total_vnd": said, "orders_total_vnd": done} \
        if said and 0 < done < said and not basket_matches(said, done) else None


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
    text = cleanup_turn_text(reply.data.get("say"))
    return ConversationTurn(
        turn_id=f"{session_id}-T{index + 1:03d}",
        speaker=speaker,  # type: ignore[arg-type]
        text=say_clock_times(text) if speaker == "A" else text,  # "10:00" from a tool result → "10 giờ sáng"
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
    # No tool outcome, no clear decision: BTC's 4 values only (dialogue_rules: comes back → hen_goi_lai, leaves → tu_choi).
    return leave_outcome(customer_text(turns)), "customer"


# Tool that carries out the customer's decision (a handoff earlier in the call does not book the callback, S094).
DECISION_TOOL = {"hen_lai": ("schedule.callback", "callback_id"), "mua": ("order.create", "order_id")}


def _decision_done(decision: str, calls: list[ToolCall]) -> bool:
    name, ok_key = DECISION_TOOL[decision]
    return any(c.name == name and ok_key in c.result and "error" not in c.result for c in calls)


def _tool_outcome(calls: list[ToolCall]) -> str | None:
    for name, ok_key, outcome in _TOOL_OUTCOMES:
        if any(call.name == name and ok_key in call.result and "error" not in call.result and _counts_as(call, outcome) for call in calls):
            return outcome
    return None


def _counts_as(call: ToolCall, outcome: str) -> bool:
    # After-sales change of an existing order (exchange, new address / recipient) counts as doi_size; a return does not.
    return outcome != "doi_size" or call.args.get("action") in ("exchange_size", "exchange_product", "update_address")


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
