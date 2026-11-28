"""Guard rules added after the 2026-11-28 test calls, and Jev blocking a risky reply when verify is "on"."""
from __future__ import annotations

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from core.agent import guard
from core.agent.judge import Judge
from core.agent.nodes import make_guard
from core.backoffice.improve.feedback.issues import verify_block_issue
from eval.runners.judge_cases_from_issues import cases_from


def test_a_transfer_said_without_the_tool():
    said = "Em chưa có thông tin để tư vấn việc này, em xin chuyển máy cho nhân viên chuyên môn."
    assert guard.claimed_transfer(said, [HumanMessage("chị kiện")])
    assert not guard.claimed_transfer(said, [ToolMessage("{}", name="handoff__transfer", tool_call_id="1")])
    assert not guard.claimed_transfer("Nếu mình muốn em chuyển máy cho nhân viên nhé?", [])


def test_noting_an_id_or_bank_number():
    assert guard.PII_ACK_RX.search("Em đã ghi nhận thông tin CCCD và số tài khoản của chị rồi ạ.")
    assert guard.PII_ACK_RX.search("Em ghi nhận số tài khoản của anh rồi ạ")
    assert not guard.PII_ACK_RX.search("Dạ shop không cần số tài khoản của mình ạ.")


def test_the_other_name_on_a_shared_phone():
    people = [{"name": "Cô Loan"}, {"name": "Dung"}]
    reply = "Số này có 2 hồ sơ, một của chị Dung và một của cô Loan."
    assert guard.other_person(reply, people, ["Chị là Dung"]) == ["Loan"]
    assert guard.other_person(reply, people, ["alo em"]) == []  # nobody named yet: the identity question is allowed


def test_warranty_months_of_a_named_model_need_a_source():
    assert guard.wrong_warranty("Máy Samsung AX40 bảo hành 12 tháng ạ.", [], "") == [12]
    assert guard.wrong_warranty("Shop bảo hành mở rộng thêm 12 tháng.", [], "") == []


async def _run(findings_answers, mode="on"):
    async def ask(state, questions):
        return findings_answers

    check = make_guard(judge=Judge(verify_mode=mode, approve_mode="off", ask=ask))
    reply = AIMessage("Dạ em sẽ gửi hình mẫu qua Zalo cho chị ạ.", id="r1")
    return await check({"messages": [HumanMessage("gửi chị xem hình đi"), reply]})


async def test_jev_blocks_a_risky_reply_when_verify_is_on():
    update = await _run({"promise": 0.95})
    event = update["guard_events"][-1]
    assert event["kinds"] == ["jev"] and event["action"] == "regenerate" and event["judge"]["findings"] == ["promise"]
    assert "hứa" in update["guard_note"]


async def test_jev_only_records_in_shadow_and_passes_a_clean_reply():
    assert "guard_events" not in await _run({"promise": 0.95}, mode="shadow")
    assert "guard_events" not in await _run({"promise": 0.05})


async def test_a_blocked_reply_becomes_a_ticket_and_a_reviewed_ticket_a_case():
    events = (await _run({"promise": 0.95}))["guard_events"]
    ticket = verify_block_issue("s1", 2, "gửi chị xem hình đi", "Dạ…", events)
    assert ticket["source"] == "verify:block" and ticket["evidence"]["findings"] == ["promise"]
    assert cases_from([ticket], set()) == []  # not reviewed yet
    ticket["review"]["decision"] = "jev_wrong"
    assert cases_from([ticket], set()) == [{"name": f"C5 {ticket['id']}", "expect": [],
                                            "state": ticket["evidence"]["judge_state"]}]


def test_which_findings_may_withdraw_a_reply():
    assert guard.blocking_findings(["unverified_availability", "contradicts"], "Bên em có RunLite 1 ạ.") == []
    assert guard.blocking_findings(["promise"], "Chị cho em xin địa chỉ, em sẽ lên đơn nhé.") == []
    assert guard.blocking_findings(["promise"], "Em sẽ theo dõi và báo ngày giao cho chị ạ.") == ["promise"]
    assert guard.blocking_findings(["unverified_policy_number", "contradicts"], "Đổi trả 14 ngày ạ.") == ["unverified_policy_number"]
    # pilot KB07: an honest "no delivery date yet, the shop will tell you" was withdrawn twice
    assert guard.blocking_findings(["promise"], "Hiện em chưa có thông tin ngày giao, bên em sẽ báo chị ạ.") == []


def test_blocked_promise_gets_its_own_note_and_fallback():
    found = {"jev": ["promise"]}
    # ask for a time only when the customer wants contact; goodbye when they refuse it or the call is closing
    assert guard.fallback(found, "khi nào có hàng lại thì nhắn chị nha") == guard.FALLBACK["promise"]
    assert guard.fallback(found, "ok e, kiem lai r nhan a nha") == guard.FALLBACK["promise"]
    assert guard.fallback(found, "xóa hết giúp anh với đừng gọi lại nữa nhé") == guard.FALLBACK["promise_bye"]
    assert guard.fallback(found, "[Hệ thống: cuộc gọi sắp kết thúc]") == guard.FALLBACK["promise_bye"]
    assert guard.fallback(found) == guard.FALLBACK["promise_bye"]
    assert guard.fallback(found, "máy này bảo hành bao lâu, nhận hàng thế nào") == guard.FALLBACK["promise_other"]
    assert "schedule__callback" in guard.note(found)
    assert guard.fallback({"jev": ["medical_opinion"]}) == guard.FALLBACK["unverified"]
