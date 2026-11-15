"""Decision tables over the judge's probabilities. Pure code: the only place that turns numbers into actions."""

from __future__ import annotations

from core.loop.judge.questions import NO, YES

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
