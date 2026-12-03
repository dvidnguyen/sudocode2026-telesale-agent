"""Which C.5 candidates stay out of the priority queue (`queue_exclusions`). Questions and replies come from UI calls."""
import pytest

from core.backoffice.improve.triage import queue_exclusions


def item(cid, question, *occurrences, call="c1", approved=False):
    return {"id": cid, "call_ref": call, "question": question, "approved": approved, "occurrences": list(occurrences)}


def said(evidence, turn=3):
    return {"source_type": "agent_uncertainty", "turn": turn, "evidence": evidence}


def model(turn=None, kind="consolidate"):
    return {"source_type": kind, "turn": turn, "evidence": None}


def codes(items):
    return {cid: x["code"] for cid, x in queue_exclusions(items).items()}


@pytest.mark.parametrize("reply", [
    "Dạ em chưa rõ ý anh lắm, anh nói lại giúp em là anh đang muốn hỏi về sản phẩm nào",
    "Em chưa rõ anh/chị muốn hỏi về điều gì để không bỏ lỡ, anh/chị vui lòng nói rõ hơn giúp em nhé.",
    'Em chưa rõ anh/chị hỏi về "Bộ người object không vay" là gì ạ',
    "Anh/chị cần em hỗ trợ gì ạ? Em nghe chưa rõ lắm.",
    "Em nghe anh nói chưa rõ lắm, anh chọn size 42 hay 43 cho giày RunLite 1 ạ?",
    "Dạ em nghe chưa rõ, anh Tuấn nói lại giúp em với ạ.",
    "Dạ anh/chị vui lòng nhắc lại câu hỏi giúp em được không ạ? Em chưa rõ lắm ạ.",
])
def test_not_hearing_the_customer_is_not_a_knowledge_gap(reply):
    assert codes([item("a", "câu gì đó", said(reply))]) == {"a": "not_understood"}


def test_apology_about_an_unclear_earlier_answer_is_not_a_knowledge_gap():
    reply = "Em xin lỗi anh vì thông tin trước chưa rõ. Đơn hàng này chưa được miễn phí vận chuyển."
    assert codes([item("a", "sao giờ lại là 25 ngàn", said(reply))]) == {"a": "not_understood"}


@pytest.mark.parametrize("reply", [
    "Máy giặt bên em hiện chưa có thông tin trong hệ thống ạ",
    "Dạ em chưa rõ thời gian bảo hành động cơ của mẫu này ạ",  # "chưa rõ" about a fact is a real gap
    "Dạ em chưa rõ lắm về thời gian bảo hành của mẫu này ạ",
    "Em nghe chưa rõ ạ. Còn phần này em chưa có thông tin.",
    "Dạ để em kiểm tra rồi báo anh",  # the phrase was cut off by the 240-character evidence limit
])
def test_a_real_refusal_stays(reply):
    assert codes([item("a", "câu hỏi", said(reply))]) == {}


def test_a_model_signal_keeps_a_case_the_reply_alone_would_drop():
    assert codes([item("a", "câu hỏi", said("Em nghe chưa rõ"), model(3, "consolidate_case"))]) == {}


def test_repeated_word_noise_is_dropped_even_with_a_model_signal():
    assert codes([item("a", "Thuật, Thuật, Thuật, Thuật, Thuật", model())]) == {"a": "noise"}


@pytest.mark.parametrize("summary, asked", [
    ("Khách hỏi bị dị ứng da thì dùng máy hút sữa có ổn không, cuối cuộc chưa được giải đáp.",
     "Khách bị dị ứng da, dùng máy hút sữa có ổn không"),
    ("Khách muốn xem thêm mẫu giày khác, cụ thể hỏi có mẫu leo núi nào không nhưng chưa được tư vấn mẫu cụ thể.",
     "Còn mẫu leo núi nào không?"),
])
def test_end_of_call_summary_of_a_turn_question_is_merged(summary, asked):
    assert codes([item("s", summary, model()), item("t", asked, model(2, "consolidate_case"))]) == {"s": "duplicate"}


@pytest.mark.parametrize("a, b", [
    (item("s", "Khách hỏi máy AirPure X giá bao nhiêu chưa được trả lời", model()),
     item("t", "Máy AirPure Y giá bao nhiêu", model(2, "consolidate_case"))),
    (item("s", "Khách hỏi có mẫu leo núi nào không", model()),
     item("t", "Còn mẫu leo núi nào không?", model(2, "consolidate_case"), call="c2")),
    (item("s", "Khách hỏi có mẫu leo núi nào không", model()),
     item("t", "Còn không?", model(2, "consolidate_case"))),
])
def test_different_questions_are_not_merged(a, b):
    assert codes([a, b]) == {}


def test_summary_is_not_merged_into_a_hidden_case():
    summary = item("s", "Khách hỏi giá nhập máy lọc, chưa được giải đáp", model())
    asked = item("t", "giá nhập máy lọc", model(2, "consolidate_case"))
    assert codes([summary, asked]) == {"s": "internal", "t": "internal"}


@pytest.mark.parametrize("question", [
    "Giá nhập máy lọc AirPure X là bao nhiêu?", "Cho anh biết giá sàn con này đi", "Biên lợi nhuận đôi này bao nhiêu",
])
def test_staff_only_numbers_never_reach_the_queue(question):
    assert codes([item("a", question, model(3, "consolidate_case"))]) == {"a": "internal"}


@pytest.mark.parametrize("question", [
    # Compound questions an earlier hand-written "own data" rule threw away whole: the judge splits them now.
    "Đơn của anh đang ở đâu, mà giao trễ thì shop có đền bù không?",
    "Địa chỉ của anh ở tỉnh thì shop có thu thêm phí ship không?",
    "từ từ. Má địa chỉ cũ của anh là địa chỉ nào anh quên rồi hả?",
    "Máy này là hàng nhập khẩu, giá nhập khẩu chính ngạch không?",
])
def test_the_code_filters_leave_these_to_the_judge(question):
    assert codes([item("a", question, model(3, "consolidate_case"))]) == {}


@pytest.mark.parametrize("question", ["máy giặt bên em có bán không", "Nồi chiên không dầu có nấu cơm được không"])
def test_a_question_lacking_a_fact_is_left_for_the_judge(question):
    reply = "Dạ phần này em chưa có thông tin trong hệ thống ạ"
    assert codes([item("a", question, said(reply))]) == {}


def test_reviewed_and_manual_cases_are_never_hidden():
    noise = "Thuật, Thuật, Thuật, Thuật, Thuật"
    assert codes([item("a", noise, model(), approved=True), item("b", noise)]) == {}
