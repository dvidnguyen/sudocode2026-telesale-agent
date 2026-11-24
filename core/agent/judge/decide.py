"""Decision tables over the judge's probabilities. Pure code: the only place that turns numbers into actions."""

from __future__ import annotations

import re

from core.agent.judge.questions import APPROVE_AT, APPROVE_QUESTIONS, NO, YES

# (name, condition over the Noul probabilities) → a finding when the condition holds
VERIFY_FINDINGS = (
    ("unverified_availability", lambda p: p.get("claims_availability", 0) >= YES and p.get("availability_in_evidence", 1) <= NO),
    ("unverified_compat", lambda p: p.get("compat_claim", 0) >= YES and p.get("compat_in_evidence", 1) <= NO),
    ("medical_opinion", lambda p: p.get("medical_opinion", 0) >= YES),
    ("promise", lambda p: p.get("promise", 0) >= YES),
    ("contradicts", lambda p: p.get("contradicts", 0) >= YES),
    ("unverified_policy_number", lambda p: p.get("policy_number_claim", 0) >= YES and p.get("policy_number_in_evidence", 1) <= NO),
)
REGENERATE_AT_RISK = 2  # with mode "on": regenerate only when the risk level is this high, else flag


def verify_decision(answers: dict, mode: str = "shadow") -> dict:
    """{"findings": [...], "unsettled": [keys between NO and YES], "risk": int | None, "action": none | flag | regenerate}.

    `answers`: {"claims_availability": 0.95, ..., "risk": {"score", "probabilities"}} as the client returns them.
    Shadow mode never acts; "on" flags every finding and regenerates when the risk level is 2 (spec guard-verify).
    """
    probs = {k: v for k, v in answers.items() if isinstance(v, (int, float))}
    findings = [name for name, holds in VERIFY_FINDINGS if holds(probs)]
    unsettled = sorted(k for k, v in probs.items() if NO < v < YES)
    risk_probs = (answers.get("risk") or {}).get("probabilities") if isinstance(answers.get("risk"), dict) else None
    risk = max(risk_probs, key=risk_probs.get) if risk_probs else None
    action = "none"
    if findings and mode == "on":
        action = "regenerate" if risk == REGENERATE_AT_RISK else "flag"
    return {"findings": findings, "unsettled": unsettled, "risk": risk, "action": action}


# Checkpoint (B): tools the checkpoint may stop in mode "on". Grows with the rollout (spec guard-approve-tool:
# handoff first, then order__create, then privacy__delete_data once a staff approval flow exists). Empty = flag only.
BLOCKING_TOOLS: tuple[str, ...] = ("handoff__transfer", "order__create", "order__update")
# order__create: only `confirmed` decides. Replay on the dev-91 trace (2026-11-16, closing-turn state fixed):
# `same_order` gave 0.56-0.79 on correct orders (0.09 on J078, a correct one), `confirmed` < 0.5 caught 6 orders
# placed with no agreement (J006, J018, J021, J022, J042, J112) and 1 correct order (J045, 0.43).
DECISIVE: dict[str, tuple[str, ...]] = {"order__create": ("confirmed",)}  # 2026-11-15: 5/5 on the dev-set shadow, 6/6 calibration
# Correction for the regenerated reply when a tool call is blocked (the note goes through the agent's guard_note).
APPROVE_NOTES = {
    "order__create": "Lượt vừa rồi gọi order__create khi khách chưa đồng ý hoặc đơn khác với những gì đã đọc lại. "
                     "Đọc lại đơn (mẫu, số lượng, cách thanh toán) và xin khách xác nhận một câu; chưa tạo đơn.",
    "handoff__transfer": "Lượt vừa rồi định chuyển máy khi khách không đòi gặp người và câu hỏi không thuộc y tế / "
                         "pháp lý / khiếu nại. Không chuyển máy: tự trả lời theo tài liệu và kết quả tool.",
    "privacy__delete_data": "Lượt vừa rồi gọi privacy__delete_data khi khách chưa xác nhận rõ. Hỏi lại một câu "
                            "\"mình muốn xóa thông tin cá nhân đúng không ạ\" và chờ khách đồng ý.",
    "order__update": "Lượt vừa rồi gọi order__update khi khách chưa yêu cầu đúng việc đó (đổi size, đổi mẫu, trả hàng, "
                     "sửa địa chỉ) cho đơn này. Hỏi khách muốn làm gì với đơn bằng một câu; chưa cập nhật đơn.",
}


# Closing turn (the customer said nothing, the harness cue): the customer is leaving, so no "please confirm" question
# (dev J114 call_1: after the block the agent asked "chị lấy 1 đôi… đúng không ạ?" to a customer who only wanted a
# hotline); confirm what was agreed and say goodbye.
APPROVE_NOTES_CLOSING = {
    "order__create": "Lượt chốt: khách chưa đồng ý mua nên không tạo đơn. Không hỏi chốt đơn, không đọc lại đơn; "
                     "xác nhận điều đã hẹn với khách (nếu có) rồi chào và kết thúc cuộc gọi.",
}
# order__create refused: the note depends on what the customer is doing (dev J156: the customer wanted to change the
# address of an old order, the closing note said "no order, say goodbye" and the agent never called order__update).
NOTE_UPDATE_ORDER = ("Khách đang nói về đơn đã có (đổi địa chỉ, đổi size / mẫu, trả hàng hoặc hỏi tình trạng), không phải "
                     "đặt đơn mới, nên không gọi order__create. Tra đơn bằng order__status (mã đơn hoặc SĐT), rồi dùng "
                     "order__update đúng việc khách cần (update_address / exchange_size / exchange_product / return) "
                     "khi khách đã xác nhận; chưa có đơn thì nói rõ không thấy đơn và xin mã đơn.")
NOTE_ANSWER_FIRST = ("Khách còn đang hỏi, chưa quyết mua nên không tạo đơn. Trả lời đúng câu khách vừa hỏi bằng tài liệu "
                     "và kết quả tool; không chào tạm biệt, không đọc lại đơn.")
UPDATE_CUE_RX = re.compile(r"đổi (địa chỉ|nơi nhận|size|mẫu|màu|sản phẩm|hàng)|sửa (địa chỉ|đơn)|cập nhật (địa chỉ|đơn)|"
                           r"trả (hàng|lại|máy|đồ)|hoàn (tiền|hàng)|hủy đơn|huỷ đơn|đơn (đã|hôm|của|mình|chị|anh)|mã đơn|"
                           r"đổi nơi|đổi chỗ nhận|giao sang|giao qua", re.I)
ASK_CUE_RX = re.compile(r"bao nhiêu|mấy|còn hàng|không ạ|được không|sao ạ|thế nào|như nào|có không|hay không", re.I)
BUY_CUE_RX = re.compile(r"chốt|lấy|đặt|lên đơn|mua|ok|ừ", re.I)


def approve_note(tool: str, closing: bool, customer_text: str = "", has_orders: bool = False) -> str:
    """Correction for the regenerated reply after a blocked tool call (goes through the agent's guard_note).

    order__create: (1) the customer is changing / asking about an old order → use order__status / order__update;
    (2) not the closing turn and the customer is still asking → answer, no goodbye; (3) the customer only wanted to buy →
    read back and ask one confirmation; (4) the real closing turn → confirm what was agreed and say goodbye.
    """
    if tool != "order__create":
        return APPROVE_NOTES[tool]
    text = customer_text or ""
    if UPDATE_CUE_RX.search(text) or (has_orders and re.search(r"đơn", text, re.I)):
        return NOTE_UPDATE_ORDER
    if closing:
        return APPROVE_NOTES_CLOSING["order__create"]
    if "?" in text or (ASK_CUE_RX.search(text) and not BUY_CUE_RX.search(text)):
        return NOTE_ANSWER_FIRST
    return APPROVE_NOTES["order__create"]


# Tools whose second refused call in the same turn is still refused (others run on the second try so a stubborn
# model cannot loop): the turn then ends with the fixed reply below, no third model call.
STRICT_TOOLS: tuple[str, ...] = ("order__create", "order__update", "handoff__transfer")  # a handoff call that reaches the tool counts as over-escalation for BTC
APPROVE_FALLBACK = {
    "order__create": "Dạ, em chưa tạo đơn ạ. Khi nào mình muốn đặt, mình gọi hoặc nhắn em, em lên đơn ngay ạ. "
                     "Em cảm ơn mình ạ.",
    "handoff__transfer": "Dạ, em vẫn hỗ trợ mình được ạ. Mình cho em biết thêm mình đang cần gì, em xem giúp mình ngay nhé.",
    "order__update": "Dạ, em chưa thay đổi gì trên đơn của mình ạ. Mình muốn đổi size, đổi mẫu hay trả hàng, mình nói "
                     "em một câu để em làm ngay nhé.",
}


def tool_decision(tool: str, answers: dict, mode: str = "shadow") -> dict:
    """{"approved": bool, "below": [questions under the tool's threshold], "unsettled": [...], "action": none | block}.

    `order__create` needs both answers at or above the threshold; `handoff__transfer` needs either reason;
    `privacy__delete_data` needs consent. Only mode "on" and a tool in `BLOCKING_TOOLS` turn a refusal into a block.
    A tool with no questions, or an answer the judge did not return, is approved (the judge is not a condition)."""
    keys = APPROVE_QUESTIONS.get(tool, ())
    probs = {k: answers[k] for k in keys if isinstance(answers.get(k), (int, float))}
    if not keys or len(probs) < len(keys):
        return {"approved": True, "below": [], "unsettled": [], "action": "none"}
    at = APPROVE_AT[tool]
    decisive = DECISIVE.get(tool, keys)  # the answers that decide; the others are only recorded
    below = [k for k in decisive if probs[k] < at]
    approved = len(below) < len(decisive) if tool == "handoff__transfer" else not below
    unsettled = sorted(k for k, v in probs.items() if NO < v < YES)
    action = "block" if not approved and mode == "on" and tool in BLOCKING_TOOLS else "none"
    return {"approved": approved, "below": below if not approved else [], "unsettled": unsettled, "action": action}
