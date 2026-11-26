"""Copilot mode (C.6 M2): the agent drafts, a staff member decides what the customer hears.

`make_confirm` is the graph node in front of `tools` in the copilot graph only (`build_graph(copilot=True)`): a tool
call that writes (`WRITE_TOOLS`) pauses the turn with `interrupt()` until a staff member approves or refuses it.
The drafted reply stays in the checkpoint as a pending `AIMessage` (`PENDING`); `CallAgent.send_reply` replaces its
text with what was really sent. `pending_of` / `action_views` / `findings_of` turn the state into what the UI shows.
`read_edits` + `edited_calls`: argument values the staff member changed on the card before approving.
`revise_messages` / `kept_numbers`: the prompt that edits the sentence the staff member is typing, and its number check.
"""

from __future__ import annotations

import json
import re
from datetime import datetime

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, RemoveMessage, SystemMessage, ToolMessage
from langgraph.types import interrupt

from core.agent import guard, pii
from core.agent.state import CallState
from core.assist.commitments import check_text
from core.assist.policy import policy
from core.assist.staff import condition_amounts, offer_only, promo_amounts, rounded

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
# Arguments a staff member may change on the card: tool → {key: kind}. Everything else (product, price, order id) comes
# from a lookup the agent made: refuse the action to change it.
EDITABLE = {"order__create": {"qty": "int", "payment": "payment", "address": "address"},
            "schedule__callback": {"callback_at": "datetime", "note": "text"},
            "order__update": {"reason": "text"}}
DEFAULTS = {"order__create": {"qty": 1, "payment": "COD"}}  # the tool's own defaults when the model left them out
PAYMENTS = ("COD", "bank", "momo", "zalopay")
MAX_QTY = 99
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
            return edited_calls(reply, decision.get("edits") or {}, state.get("pii"))
        names = ", ".join(TOOL_LABELS[c["name"]].lower() for c in writes)
        why = (decision.get("reason") or "").strip()
        note = (f"## Sửa câu trả lời\n- Nhân viên KHÔNG duyệt thao tác: {names}."
                + (f" Lý do: {why}." if why else "")
                + " Trong lượt này không gọi lại thao tác đó như cũ, không nói là đã làm. Viết câu trả lời khác cho khách.")
        # guard_attempts 1: the guard may not force the refused tool again in this turn
        return {"messages": [RemoveMessage(id=reply.id)], "guard_note": note, "guard_attempts": 1, "guard_force_tool": ""}

    return confirm


def read_edits(view: dict, edits: dict[str, dict[str, str]], vault: dict | None, on: str | None) -> dict[str, dict]:
    """The staff member's edits checked against the paused action (`pending_of` view): {call id: {key: value}}, unchanged
    values left out. ValueError (text for the staff) on a field that cannot be edited or a value that cannot be used."""
    actions = {a["id"]: a for a in view["actions"]}
    out: dict[str, dict] = {}
    for a in view["actions"]:
        for f in a["fields"]:
            if f["edit"] == "address" and not f["value"] and not edits.get(a["id"], {}).get(f["key"], "").strip():
                raise ValueError("chưa có địa chỉ giao, bấm Sửa để nhập")
    for call_id, values in edits.items():
        action = actions.get(call_id)
        if action is None:
            raise ValueError("thao tác đã đổi, xem lại thẻ")
        shown = {f["key"]: f for f in action["fields"]}
        for key, raw in values.items():
            kind = EDITABLE.get(action["tool"], {}).get(key)
            if kind is None:
                raise ValueError(f"không sửa được {FIELD_LABELS.get(key, key).lower()} trên thẻ")
            value = str(raw).strip()
            if value != shown[key]["value"]:
                out.setdefault(call_id, {})[key] = _edit_value(kind, key, value, vault, on)
    return out


def _edit_value(kind: str, key: str, value: str, vault: dict | None, on: str | None):
    label = FIELD_LABELS[key].lower()
    if kind == "int":
        if not value.isdecimal() or not 1 <= int(value) <= MAX_QTY:
            raise ValueError(f"{label} phải từ 1 đến {MAX_QTY}")
        return int(value)
    if kind == "payment":
        if value not in PAYMENTS:
            raise ValueError(f"{label} phải là {', '.join(PAYMENTS)}")
        return value
    if kind == "address":
        if pii.not_an_address(value) or "[ADDRESS_" in pii.speak(value, vault):
            raise ValueError(f"{label} chưa dùng được")
        return value
    if kind == "datetime":
        try:
            at = datetime.fromisoformat(value)
        except ValueError:
            raise ValueError(f"{label} phải có ngày và giờ") from None
        if on and at.date().isoformat() < on:
            raise ValueError(f"{label} đã qua")
        return at.strftime("%Y-%m-%dT%H:%M")
    return value


def edited_calls(reply: AIMessage, edits: dict[str, dict], vault: dict | None) -> dict:
    """State update that puts the staff member's values into the paused tool calls (same message id). An address goes to
    the vault and its token to the arguments; the note tells the model which values ran."""
    if not edits:
        return {}
    calls, said, vault = [], [], dict(vault or {})
    for call in reply.tool_calls:
        args = dict(call["args"])
        for key, value in edits.get(call["id"], {}).items():
            if EDITABLE[call["name"]][key] == "address":
                vault, value = pii.add(vault, "ADDRESS", value)
            elif isinstance(value, str):
                value, vault = pii.redact(value, vault)
            args[key] = value
            said.append(f"{FIELD_LABELS[key].lower()}: {value}")
        calls.append({**call, "args": args})
    raw = {k: v for k, v in reply.additional_kwargs.items() if k != "tool_calls"}  # the provider's copy of the old arguments
    note = ("## Sửa câu trả lời\n- Nhân viên đã sửa thao tác trước khi duyệt, thao tác chạy với: " + "; ".join(said)
            + ". Trả lời khách theo đúng giá trị đã sửa và kết quả tool, không nhắc giá trị cũ.")
    return {"messages": [reply.model_copy(update={"tool_calls": calls, "additional_kwargs": raw})], "pii": vault,
            "guard_note": note}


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


# The customer talks about where to deliver in this turn ("giao về 25 Lê Văn Lương", "đổi địa chỉ").
DELIVER_RX = re.compile(r"địa chỉ|\b(giao|ship|gửi|chuyển)\b[^.?!\n]{0,20}\b(về|đến|tới|qua|sang|cho)\b[^.?!\n]{0,12}\d", re.I)
ADDRESS_NOTES = {"unknown": "Agent chưa đọc ra địa chỉ khách nói, bấm Sửa để nhập.",
                 "profile": "Agent chưa đọc ra địa chỉ khách nói, đây là địa chỉ trong hồ sơ.",
                 "said": "Khách vừa nhắc chỗ giao trong lượt này, kiểm lại địa chỉ."}


def _address_note(token: str, shown: str, values: dict) -> tuple[str, str]:
    """(address the tool would use, what the staff should check). A token with no value in the vault falls back to the
    remembered address, as order__create does."""
    customer = next((m.text for m in reversed(values.get("messages") or []) if isinstance(m, HumanMessage)), "")
    if shown.startswith("[ADDRESS_"):
        kept = str((((values.get("brief") or {}).get("profile_facts") or {}).get("address") or {}).get("value") or "")
        return kept, ADDRESS_NOTES["profile" if kept else "unknown"]
    if DELIVER_RX.search(customer) and token not in customer and shown not in customer:
        return shown, ADDRESS_NOTES["said"]
    return shown, ""


def action_views(message: AIMessage, values: dict) -> list[dict]:
    """The write calls of a paused message as the card shows them: label + readable arguments (address restored),
    `edit` = how the field can be changed (EDITABLE) or None, `note` = what to check about it."""
    out, vault = [], values.get("pii")
    for call in message.tool_calls:
        if call["name"] not in WRITE_TOOLS:
            continue
        editable = EDITABLE.get(call["name"], {})
        args = {k: v for k, v in (call.get("args") or {}).items() if v not in (None, "", [])}
        args = {**args, **{k: v for k, v in DEFAULTS.get(call["name"], {}).items() if k not in args}}
        fields = []
        for key, value in [*args.items(), *((k, "") for k in editable if k not in args)]:
            text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
            shown, note = pii.speak(text, vault), ""
            if editable.get(key) == "address":
                shown, note = _address_note(text, shown, values) if text else ("", ADDRESS_NOTES["unknown"])
            fields.append({"key": key, "label": FIELD_LABELS.get(key, key), "value": shown, "edit": editable.get(key), "note": note})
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
        view.update(kind="action", actions=action_views(last, values))
    elif isinstance(last, AIMessage):
        view.update(kind="reply", text=pii.speak(last.text, values.get("pii")), fallback=last.response_metadata.get("fallback"))
    return view


def findings_of(text: str, messages: list[BaseMessage], brief: dict | None, docs_text: str, on: str | None) -> list[dict]:
    """What is wrong with a reply about to be sent, errors first: the guard's findings, then the policy rules
    (core/assist/commitments.py): [{"kind", "severity", "message", "quote", "source", "suggestion"}]. The sender is a
    person, so "claims to be human" is not one of them."""
    found = guard.problems(text, messages, guard.extra_of(brief, docs_text), (brief or {}).get("must_not_ask"))
    found.pop("human", None)
    if "price" in found:  # policy thresholds and roundings are not prices ("đơn từ 2.000.000đ", "hơn 4,8 triệu")
        known = guard.grounded(messages, guard.extra_of(brief, docs_text))
        limits = condition_amounts(text, policy()) | promo_amounts(text)
        found["price"] = [v for v in found["price"] if v not in limits and not rounded(text, v, known)]
        if not found["price"]:
            found.pop("price")
    if "unbooked" in found and offer_only(text):  # "để em đặt lịch cho chị" offers, it does not claim
        found.pop("unbooked")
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


# What to do about a guard finding (they carry no suggestion of their own), for the edit only.
FIX_HINTS = {"unbooked": "Chưa làm thì không nói đã làm: đổi thành \"để em … cho chị\", bỏ phần hẹn kết quả của việc đó.",
             "internal": "Bỏ hẳn phần nội bộ.", "unsourced": "Bỏ khẳng định này.", "unverified": "Đổi thành sẽ kiểm tra rồi báo lại.",
             "reask": "Bỏ câu hỏi lại.", "internal_ask": "Từ chối nhẹ nhàng, không nêu thông tin nội bộ."}
REVISE_FACTS_MAX = 4000  # characters of tool results / documents given to the edit
NUMBER_RX = re.compile(r"\d[\d.,:/]*\d|\d")
REVISE_SYSTEM = """Bạn sửa câu mà nhân viên bán hàng SẮP GỬI cho khách qua tin nhắn.
- Chỉ trả về câu đã sửa, một đoạn, không giải thích, không ngoặc kép.
- Sửa ngay trên câu của nhân viên, giữ ý và cách xưng hô của họ. Không viết câu khác, không thêm lời mời hay thông tin mới.
- Số tiền, ngày giờ, mã, tên sản phẩm: chỉ dùng cái có trong câu hoặc trong DỮ KIỆN. Không hứa điều DỮ KIỆN không có.
- Không đọc mã SKU hay mã tài liệu cho khách, trừ mã nhân viên đã viết.
- [ADDRESS_n], [PHONE_n] giữ nguyên."""


def numbers(text: str) -> list[str]:
    return sorted(re.sub(r"[.,]", "", n) for n in NUMBER_RX.findall(text))


def kept_numbers(before: str, after: str) -> bool:
    """A change of tone keeps every number (amounts, dates, codes) of the sentence."""
    return numbers(before) == numbers(after)


def facts_text(messages: list[BaseMessage], docs_text: str) -> str:
    """Latest tool results of the call, then the documents of the turn, newest first, cut to REVISE_FACTS_MAX."""
    results = [f"{m.name}: {m.text}" for m in reversed(messages) if isinstance(m, ToolMessage)]
    return "\n".join([*results[:4], docs_text.strip()]).strip()[:REVISE_FACTS_MAX]


def revise_messages(text: str, messages: list[BaseMessage], docs_text: str, findings: list[dict], hint: str,
                    retry: str = "", customer_name: str = "") -> list[BaseMessage]:
    """Prompt of one edit of `text` (redacted): fix `findings` with the facts of the call, or change the tone (`hint`,
    no facts: nothing to add)."""
    customer = next((m.text for m in reversed(messages) if isinstance(m, HumanMessage)), "")
    if findings:
        todo = ["VIỆC: sửa đúng những chỗ sai dưới đây, phần còn lại giữ nguyên chữ của nhân viên. Có số đúng trong DỮ KIỆN thì "
                "thay bằng số đó, không có thì bỏ chỗ sai. Không chuyển sang chào sản phẩm, giá hay ưu đãi mà câu cũ không nhắc, không dài hơn câu cũ quá nửa câu. "
                'Ví dụ: "Em giảm thêm 10% rồi giao mai cho chị nha." → "Em chưa giảm thêm được nhưng giao mai cho chị nha.". '
                '"Em báo kho rồi, chị yên tâm." (chưa báo) → "Để em báo kho rồi nhắn lại chị nha."']
        for f in findings:
            line = f"- {f['message']} {f['suggestion'] or FIX_HINTS.get(f['kind'], '')}".rstrip()
            if f.get("quote"):
                line += f" Chỗ sai: \"{f['quote']}\"."
            if f.get("source"):
                line += f" Căn cứ {f['source']['chunk_id']}: {f['source']['excerpt']}"
            todo.append(line)
    else:
        todo = [f"VIỆC: đổi cách nói theo yêu cầu: {hint}. Phải khác rõ câu cũ về giọng, nhưng giữ đủ thông tin và mọi con số, "
                "không thêm thông tin nào câu cũ không có."]
    if retry:
        todo.append(f"LẦN TRƯỚC CHƯA ĐẠT: {retry}")
    body = [f"KHÁCH{f' ({customer_name})' if customer_name else ''} VỪA NÓI: {customer}", f"CÂU CỦA NHÂN VIÊN: {text}", "\n".join(todo)]
    if findings:
        body.append(f"DỮ KIỆN:\n{facts_text(messages, docs_text) or '(không có)'}")
    return [SystemMessage(REVISE_SYSTEM), HumanMessage("\n\n".join(body))]
