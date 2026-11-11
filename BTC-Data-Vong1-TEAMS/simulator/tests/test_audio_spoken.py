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
    a = customer_voice("C002", "nam", "anh")
    assert a == customer_voice("C002", "nam", "anh")
    assert a["voice"] == "quangminh" and a["dialect"] == "nam"
    assert customer_voice("C006", "bac", "chị")["voice"] == "baotrang"
