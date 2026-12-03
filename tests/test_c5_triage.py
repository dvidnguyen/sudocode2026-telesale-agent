"""C.5 cause suggestions (`core/backoffice/improve/triage.py`): pure rules, no database or model."""
import pytest

from core.backoffice.improve.triage import is_false_reask, suggest_gap, written_without_error


def turn(n=1, *, tools=(), docs=()):
    return {"turn": n, "tool_calls": [{"name": name, "status": status, "summary": "x"} for name, status in tools],
            "retrieved_docs": [{"chunk_id": d} for d in docs]}


@pytest.mark.parametrize("question, category, handoff", [
    ("Thuật, Thuật, Thuật, Thuật, Thuật, Thuật", "unclear", False),
    ("Khách bị dị ứng da, dùng máy hút sữa có ổn không", "knowledge_gap", True),
    ("Cho anh gặp quản lý được không", "knowledge_gap", True),
    ("Bớt thêm cho anh được không", "unclear", False),
    ("Bên kia rẻ hơn mà", "unclear", False),
    ("Alo em ơi", "unclear", False),
    ("Đơn hàng anh đặt trước đó hiện đang ở đâu?", "tool", False),
    ("AirPure Y còn hàng không em", "tool", False),
])
def test_suggest_gap_clear_cases(question, category, handoff):
    got = suggest_gap(question)
    assert (got["category"], got["handoff"]) == (category, handoff)
    assert got["reason"] and got["check"]


@pytest.mark.parametrize("question", [
    "Xe đẩy Combi gấp lại kích thước bao nhiêu cm?",  # "bao nhiêu" alone is not a price question
    "Đôi này thuộc dòng nào vậy em",  # "thuộc" is not "thuốc"
    "máy giặt bên em có bán không",
    "Còn mẫu leo núi nào không?",
])
def test_suggest_gap_does_not_guess_between_th1_and_th2(question):
    got = suggest_gap(question)
    assert got["category"] is None and got["confidence"] is None


def test_suggest_gap_uses_only_the_turns_the_candidate_was_raised_on():
    turns = [turn(1, tools=[("catalog.search", "error")]), turn(2, docs=["SP-AIR-02"])]
    on_error = suggest_gap("Máy này lọc được gì", turns, [1])
    elsewhere = suggest_gap("Máy này lọc được gì", turns, [2])
    assert on_error["category"] == "tool" and "Lượt 1" in on_error["evidence"][0]
    assert elsewhere["category"] is None and "SP-AIR-02" in elsewhere["evidence"][0]


def test_suggest_gap_empty_search_is_a_weak_tool_hint():
    got = suggest_gap("Bình Pigeon dùng sao", [turn(1, tools=[("catalog.search", "empty")])], [1])
    assert (got["category"], got["confidence"]) == ("tool", "low")


def test_suggest_gap_without_question():
    assert suggest_gap(None)["category"] is None


def reask(removed, kinds=("reask",), action="regenerate"):
    return {"kinds": list(kinds), "action": action, "removed": removed}


def test_false_reask_when_guard_removes_the_question_about_the_new_item():
    # UI session 769bdc5d, turn 3
    events = [reask("Anh chị muốn đổi sang mẫu nào ạ? Em cần mã hoặc tên mẫu mới để hỗ trợ đổi cho anh chị."),
              reask("Anh chị muốn đổi sang mẫu nào ạ? Em cần mã hoặc tên mẫu mới để kiểm tra giúp.", action="fallback")]
    assert is_false_reask(events)


@pytest.mark.parametrize("events", [
    [],
    [reask("Anh đang quan tâm mẫu nào ạ?")],  # really asking again
    [reask("Anh muốn đổi sang mẫu nào ạ?", kinds=("reask", "price"))],  # another rule also fired
    [reask("Anh muốn đổi sang mẫu nào ạ?"), reask("Phòng mình bao nhiêu mét vuông ạ?")],
    [reask("Em đổi sang mẫu mới cho mình rồi ạ. Phòng mình rộng bao nhiêu ạ?")],  # the question is not about the new item
])
def test_false_reask_stays_off_otherwise(events):
    assert not is_false_reask(events)


def test_written_without_error_ignores_reads_and_failures():
    calls = [{"name": "order.status", "status": "ok"}, {"name": "order.update", "status": "error"},
             {"name": "order.create", "status": "ok"}]
    assert written_without_error(calls) == ["order.create"]
