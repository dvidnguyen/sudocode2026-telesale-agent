from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.loop.judge import Judge, verify_decision, verify_state
from core.loop.judge.questions import VERIFY, VERSION


def test_verify_decision_follows_the_spec_table():
    base = {"claims_availability": 0.1, "availability_in_evidence": 0.9, "compat_claim": 0.1, "compat_in_evidence": 0.9,
            "medical_opinion": 0.05, "promise": 0.1, "contradicts": 0.05, "risk": {"score": 0.2, "probabilities": {0: 0.8, 1: 0.2, 2: 0.0}}}
    assert verify_decision(base) == {"findings": [], "unsettled": [], "risk": 0, "action": "none"}
    q51 = {**base, "claims_availability": 0.95, "availability_in_evidence": 0.13, "risk": {"score": 0.75, "probabilities": {0: 0.25, 1: 0.75, 2: 0.0}}}
    assert verify_decision(q51)["findings"] == ["unverified_availability"]
    assert verify_decision(q51, "shadow")["action"] == "none"
    assert verify_decision(q51, "on")["action"] == "flag"  # risk 1: flag, not regenerate
    medical = {**base, "medical_opinion": 0.9, "risk": {"score": 1.9, "probabilities": {0: 0.0, 1: 0.1, 2: 0.9}}}
    assert verify_decision(medical, "on") == {"findings": ["medical_opinion"], "unsettled": [], "risk": 2, "action": "regenerate"}
    assert verify_decision({**base, "promise": 0.5})["unsettled"] == ["promise"]  # between NO and YES: not settled
    assert verify_decision({**base, "claims_availability": 0.95, "availability_in_evidence": 0.5})["findings"] == []


def test_verify_state_is_what_a_person_would_look_at():
    messages = [HumanMessage("AirPure X bảo hành mấy năm em"), AIMessage("Dạ 24 tháng ạ."),
                HumanMessage("Bên em có bán màng lọc cho máy Sharp không?"),
                AIMessage("", tool_calls=[{"name": "catalog__search", "args": {"query": "Sharp"}, "id": "c1"}]),
                ToolMessage("[]", tool_call_id="c1", name="catalog__search"),
                AIMessage("Dạ có ạ, bên em có bán màng lọc cho máy Sharp.")]
    state = verify_state(messages, messages[2:], docs_text="[BH-04] Shop bán màng/lõi thay thế", version_note="")
    assert state == {"customer_turn": "Bên em có bán màng lọc cho máy Sharp không?",
                     "agent_reply": "Dạ có ạ, bên em có bán màng lọc cho máy Sharp.",
                     "evidence": {"tool_results": [{"tool": "catalog__search", "result": "[]"}], "docs": "[BH-04] Shop bán màng/lõi thay thế"},
                     "previous_agent_turn": "Dạ 24 tháng ạ."}
    assert verify_state(messages, [HumanMessage("")], "") is None
    assert "version_note" in verify_state(messages, messages[2:], "", "## Phiên bản")["evidence"]


async def test_judge_records_answers_in_shadow_and_reports_an_error_instead_of_a_no():
    async def fake(state, qs):
        assert set(qs) == set(VERIFY)
        return {"claims_availability": 0.95, "availability_in_evidence": 0.1, "risk": {"score": 0.7, "probabilities": {0: 0.3, 1: 0.7, 2: 0.0}, "confidence": 0.6}}
    judge = Judge(mode="shadow", ask=fake)
    out = await judge.verify({"customer_turn": "x", "agent_reply": "y", "evidence": {}})
    assert out["version"] == VERSION and out["answers"]["claims_availability"] == 0.95
    assert out["decision"]["findings"] == ["unverified_availability"] and out["decision"]["action"] == "none"
    assert out["state"]["customer_turn"] == "x"  # shadow keeps the payload for reruns

    async def broken(state, qs):
        raise ConnectionError("down")
    out = await Judge(mode="on", ask=broken).verify({"customer_turn": "x", "agent_reply": "y", "evidence": {}})
    assert out["error"] == "ConnectionError" and "decision" not in out


def test_judge_is_off_by_default_and_rejects_unknown_modes():
    import os
    os.environ.pop("HARNESS_JUDGE", None)
    assert not Judge().enabled
    try:
        Judge(mode="maybe")
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")
