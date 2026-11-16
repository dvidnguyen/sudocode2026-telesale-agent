"""check_turn rejects spoken_text that would break TTS input or the ASR ground truth."""

from core.speech import normalize
from simulator.audio.spoken import check_turn, skip_reason
from simulator.audio.voices import customer_voice


def _types(source, out, dialect="nam"):
    return {e["type"] for e in check_turn(source, normalize(source, dialect), out, dialect)}


def test_accepts_faithful_spoken_rewrite():
    src = "Dạ AirPure Y là 5.200.000đ ạ, anh/chị muốn lên đơn không?"
    out = "Dạ e pia y là năm triệu hai trăm ngàn ạ, anh muốn lên đơn không?"
    assert _types(src, out) == set()


def test_rejects_digits_lost_phrase_and_wrong_dialect():
    src = "Giá 5.200.000đ ạ."
    assert {"digit", "lost_phrase"} <= _types(src, "Giá 5,2 triệu ạ.")
    assert "dialect" in _types(src, "Giá năm triệu hai trăm nghìn ạ, năm triệu hai trăm ngàn.")


def test_rejects_respelling_symbols_and_new_pronoun():
    src = "Anh muốn hỏi có ship không em?"
    assert "respelling" in _types(src, "Anh muốn hỏi có ship hông em?")
    assert "symbol" in _types(src, "Anh/chị muốn hỏi có ship không em?")
    assert "pronoun" in _types(src, "Chị muốn hỏi có ship không em?")


def test_rejects_dropped_content_word_and_changed_question():
    src = "Combi mắc quá, đổi qua Joie Pact coi rẻ hơn hông em?"
    types = _types(src, "com bi quá, đổi qua giôi pắc coi rẻ hơn nha em?")
    assert "dropped_word" in types


def test_allows_particle_swap_and_slash_choice():
    src = "Dạ anh/chị cho em xin địa chỉ nhé?"
    assert _types(src, "Dạ anh cho em xin địa chỉ nha?") == set()


def test_rejects_dropped_politeness_particle():
    src = "Dạ em ghi nhận rồi ạ."
    assert "dropped_word" in _types(src, "Dạ em ghi nhận rồi nha.")
    assert _types(src, "Dạ em ghi nhận rồi nha ạ.") == set()


def test_rejects_added_content():
    src = "Dạ máy còn hàng ạ."
    assert "added_word" in _types(src, "Dạ máy còn hàng và đang giảm giá mạnh ạ.")


def test_respelling_allowed_when_source_has_it():
    src = "Bên em không bớt thì có tặng thêm gì nữa hông?"
    assert _types(src, src) == set()


def test_skip_leaked_tool_call():
    assert skip_reason('{"tool_calls":[{"name":"handoff.transfer"}]}')
    assert skip_reason("Dạ em chuyển máy ạ.") is None
    assert skip_reason("  ")  # agent turn with only a tool call


def test_range_written_with_hyphen_may_become_den():
    src = "Tầm ba-bốn giờ chiều em gọi anh nhé."
    assert _types(src, "Tầm ba đến bốn giờ chiều em gọi anh nhé.", "bac") == set()


def test_customer_voice_is_stable_per_customer():
    a = customer_voice("C006", "bac", "chị")
    assert a == customer_voice("C006", "bac", "chị")
    assert a["voice"] == "Đoan Trang" and a["dialect"] == "bac"
    assert customer_voice("C002", "nam", "chị")["voice"] == "Mỹ Duyên"
    assert customer_voice("C010", "trung", "anh")["voice"] == "Quang Sơn"  # trung had no voice with ZeroTTS
    assert customer_voice("C010", "trung", "chị")["voice"] == "Ngọc Trân"
    assert customer_voice("C001", "bac", "anh")["voice"] == "Thanh Bình"
    assert customer_voice("C001", "nam", "chú")["voice"] == "Adam"


def test_trung_reads_numbers_like_nam():
    from core.speech import normalize
    from simulator.audio.spoken import check_turn, tn_dialect
    tn = normalize("Giá 1.500.000đ", tn_dialect("trung"))
    assert "ngàn" in tn.text
    assert check_turn("Giá 1.500.000đ", tn, tn.text + " nghe.", "trung") == []


def test_written_slashes_are_said_in_words():
    from simulator.audio.spoken import spoken_tn
    assert spoken_tn("giá 590.000đ/cái", "bac").text == "giá năm trăm chín mươi nghìn mỗi cái"
    assert spoken_tn("mẫu 4L/6.2L", "nam").text == "mẫu bốn lít hoặc sáu phẩy hai lít"
    assert spoken_tn("ngày 16/10", "bac").text == "ngày mười sáu tháng mười"


def test_heights_model_alternatives_and_filter_grades_are_said_in_words():
    from simulator.audio.spoken import spoken_tn
    assert spoken_tn("chiều cao 1m65", "bac").text == "chiều cao một mét sáu mươi lăm"
    assert spoken_tn("màng lọc AirPure X/Y", "bac").text == "màng lọc e pia x hoặc e pia y"
    out = spoken_tn("có HEPA H13", "bac").text
    assert "13" not in out and "hát mười ba" in out
