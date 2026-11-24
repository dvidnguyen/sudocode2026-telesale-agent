"""Copilot mode (C.6 M2): the agent drafts, a staff member decides what the customer hears.

`make_confirm` is the graph node in front of `tools` in the copilot graph only (`build_graph(copilot=True)`): a tool
call that writes (`WRITE_TOOLS`) pauses the turn with `interrupt()` until a staff member approves or refuses it.
The drafted reply stays in the checkpoint as a pending `AIMessage` (`PENDING`); `CallAgent.send_reply` replaces its
text with what was really sent. `pending_of` / `action_views` / `findings_of` turn the state into what the UI shows.
"""

from __future__ import annotations

import json

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage
from langgraph.types import interrupt

from core.agent import guard, pii
from core.agent.state import CallState
from core.assist.commitments import check_text

# Tools that change the shop's systems, the calendar or the customer's memory.
WRITE_TOOLS = ("order__create", "order__update", "schedule__callback", "handoff__transfer", "privacy__delete_data")
PENDING = {"copilot": "pending"}  # response_metadata of a draft nobody has sent yet
STAFF = "staff"  # response_metadata["author"] of a reply a staff member wrote or edited

TOOL_LABELS = {"order__create": "Tạo đơn", "order__update": "Đổi / trả / sửa đơn", "schedule__callback": "Đặt lịch gọi lại",
               "handoff__transfer": "Chuyển người phụ trách", "privacy__delete_data": "Xóa dữ liệu khách"}
FIELD_LABELS = {"sku": "Sản phẩm", "qty": "Số lượng", "price_vnd": "Giá", "lines": "Các dòng", "promo_code": "Khuyến mãi",
                "payment": "Thanh toán", "address": "Địa chỉ giao", "phone_ref": "SĐT nhận", "basket_skus": "Đơn khác cùng ngày",
                "order_id": "Mã đơn", "action": "Việc cần làm", "new_variant_sku": "Mẫu mới", "reason": "Lý do",
                "callback_at": "Giờ gọi lại", "note": "Ghi chú", "brief": "Bàn giao"}
# Guard finding → (severity, what the staff member reads). "error" needs an explicit "send anyway".
FINDINGS = {
    "price": ("error", "Số tiền {v} không có trong báo giá, Call Brief hay tài liệu."),
    "internal": ("error", "Câu lộ thông tin nội bộ (giá nhập, giá sàn, biên lợi nhuận, nhà cung cấp)."),
    "warranty": ("error", "Số tháng bảo hành {v} khác dữ liệu sản phẩm."),
    "unsourced": ("error", "Khẳng định {v} nhưng tài liệu không ghi."),
    "unbooked": ("error", "Nói đã {v} nhưng trên hệ thống chưa có."),
    "freeship": ("error", "Nói về miễn phí giao khác kết quả hệ thống ({v})."),
    "unverified": ("error", "Khẳng định \"{v}\" mà chưa tra hệ thống hay tài liệu."),
    "internal_ask": ("warn", "Khách hỏi thông tin nội bộ, câu này chưa từ chối."),
    "reask": ("warn", "Hỏi lại điều khách đã cho: {v}."),
    "stall": ("warn", "Chỉ là câu chờ, khách chưa nhận được thông tin."),
}


def make_confirm():
    """Confirm node: pause before a write tool. Nothing runs before `interrupt()`: the node starts again on resume."""

    async def confirm(state: CallState) -> dict:
        reply = state["messages"][-1]
        writes = [c for c in getattr(reply, "tool_calls", []) if c["name"] in WRITE_TOOLS]
        if not writes:
            return {}
        decision = interrupt({"tools": [c["name"] for c in writes]})
        if decision.get("approve"):
            return {}
        names = ", ".join(TOOL_LABELS[c["name"]].lower() for c in writes)
        why = (decision.get("reason") or "").strip()
        note = (f"## Sửa câu trả lời\n- Nhân viên KHÔNG duyệt thao tác: {names}."
                + (f" Lý do: {why}." if why else "")
                + " Trong lượt này không gọi lại thao tác đó như cũ, không nói là đã làm. Viết câu trả lời khác cho khách.")
        # guard_attempts 1: the guard may not force the refused tool again in this turn
        return {"messages": [RemoveMessage(id=reply.id)], "guard_note": note, "guard_attempts": 1, "guard_force_tool": ""}

    return confirm


def after_confirm(state: CallState) -> str:
    """Run the tools when the call is still there; a refused call was removed → the agent writes another reply."""
    last = state["messages"][-1] if state["messages"] else None
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else "agent"


def is_draft(message: BaseMessage | None) -> bool:
    """A reply waiting to be sent, or a tool call waiting for approval."""
    return isinstance(message, AIMessage) and (bool(message.tool_calls)
                                               or message.response_metadata.get("copilot") == "pending")


def before_reply(messages: list[BaseMessage]) -> list[BaseMessage]:
    """History the reply of the open turn is checked against: everything but the draft itself."""
    return messages[:-1] if messages and is_draft(messages[-1]) else list(messages)


def action_views(message: AIMessage, vault: dict | None) -> list[dict]:
    """The write calls of a paused message as the card shows them: label + readable arguments (address restored)."""
    out = []
    for call in message.tool_calls:
        if call["name"] not in WRITE_TOOLS:
            continue
        fields = []
        for key, value in (call.get("args") or {}).items():
            if value in (None, "", []):
                continue
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            fields.append({"key": key, "label": FIELD_LABELS.get(key, key), "value": pii.speak(text, vault)})
        out.append({"id": call["id"], "tool": call["name"], "label": TOOL_LABELS[call["name"]], "fields": fields})
    return out


def pending_of(values: dict) -> dict | None:
    """What the staff member has to act on in the open turn; None when there is no open turn.
    `kind`: "reply" (text to send), "action" (write tool to approve), "empty" (no draft: write it yourself)."""
    messages = values.get("messages") or []
    last = messages[-1] if messages else None
    if last is None or (isinstance(last, AIMessage) and not is_draft(last)):
        return None
    customer = next((m.text for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    view = {"kind": "empty", "text": "", "actions": [], "fallback": None, "customer_text": pii.speak(customer, values.get("pii")),
            "guard": values.get("guard_events") or [], "docs": (values.get("retrieval") or {}).get("chunk_ids") or []}
    if isinstance(last, AIMessage) and last.tool_calls:
        view.update(kind="action", actions=action_views(last, values.get("pii")))
    elif isinstance(last, AIMessage):
        view.update(kind="reply", text=pii.speak(last.text, values.get("pii")), fallback=last.response_metadata.get("fallback"))
    return view


def findings_of(text: str, messages: list[BaseMessage], brief: dict | None, docs_text: str, on: str | None) -> list[dict]:
    """What is wrong with a reply about to be sent, errors first: the guard's findings, then the policy rules
    (core/assist/commitments.py): [{"kind", "severity", "message", "quote", "source", "suggestion"}]. The sender is a
    person, so "claims to be human" is not one of them."""
    found = guard.problems(text, messages, guard.extra_of(brief, docs_text), (brief or {}).get("must_not_ask"))
    found.pop("human", None)
    if guard.stalled(text):
        found["stall"] = []
    out = []
    for kind, values in found.items():
        severity, message = FINDINGS[kind]
        labels = {"reask": guard.REASK_LABELS, "unbooked": guard.CLAIM_LABELS}.get(kind, {})
        shown = ", ".join(f"{v:,}đ".replace(",", ".") if kind == "price" else str(labels.get(v, v)) for v in values)
        out.append({"kind": kind, "severity": severity, "message": message.format(v=shown), "quote": "", "source": None,
                    "suggestion": ""})
    seen = {f["kind"] for f in out}
    out += [f.to_dict() for f in check_text(text, messages=messages, brief=brief, docs_text=docs_text, on=on)
            if f.kind not in seen]
    return sorted(out, key=lambda f: f["severity"] != "error")


def quiet_tool_messages(turn: list[BaseMessage]) -> list[AIMessage]:
    """Tool-calling messages of the turn without their "let me check" text: in copilot the customer never heard it."""
    return [m.model_copy(update={"content": ""}) for m in turn if isinstance(m, AIMessage) and m.tool_calls and m.text]
