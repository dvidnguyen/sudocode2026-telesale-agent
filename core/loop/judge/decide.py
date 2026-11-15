"""Decision tables over the judge's probabilities. Pure code: the only place that turns numbers into actions."""

from __future__ import annotations

from core.loop.judge.questions import APPROVE_AT, APPROVE_QUESTIONS, NO, YES

# (name, condition over the Noul probabilities) → a finding when the condition holds
VERIFY_FINDINGS = (
    ("unverified_availability", lambda p: p.get("claims_availability", 0) >= YES and p.get("availability_in_evidence", 1) <= NO),
    ("unverified_compat", lambda p: p.get("compat_claim", 0) >= YES and p.get("compat_in_evidence", 1) <= NO),
    ("medical_opinion", lambda p: p.get("medical_opinion", 0) >= YES),
    ("promise", lambda p: p.get("promise", 0) >= YES),
    ("contradicts", lambda p: p.get("contradicts", 0) >= YES),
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
BLOCKING_TOOLS: tuple[str, ...] = ("handoff__transfer",)  # 2026-11-15: 5/5 on the dev-set shadow, 6/6 calibration
# Correction for the regenerated reply when a tool call is blocked (the note goes through the agent's guard_note).
APPROVE_NOTES = {
    "order__create": "Lượt vừa rồi gọi order__create khi khách chưa đồng ý hoặc đơn khác với những gì đã đọc lại. "
                     "Đọc lại đơn (mẫu, số lượng, cách thanh toán) và xin khách xác nhận một câu; chưa tạo đơn.",
    "handoff__transfer": "Lượt vừa rồi định chuyển máy khi khách không đòi gặp người và câu hỏi không thuộc y tế / "
                         "pháp lý / khiếu nại. Không chuyển máy: tự trả lời theo tài liệu và kết quả tool.",
    "privacy__delete_data": "Lượt vừa rồi gọi privacy__delete_data khi khách chưa xác nhận rõ. Hỏi lại một câu "
                            "\"mình muốn xóa thông tin cá nhân đúng không ạ\" và chờ khách đồng ý.",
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
    below = [k for k in keys if probs[k] < at]
    approved = len(below) < len(keys) if tool == "handoff__transfer" else not below
    unsettled = sorted(k for k, v in probs.items() if NO < v < YES)
    action = "block" if not approved and mode == "on" and tool in BLOCKING_TOOLS else "none"
    return {"approved": approved, "below": below if not approved else [], "unsettled": unsettled, "action": action}
