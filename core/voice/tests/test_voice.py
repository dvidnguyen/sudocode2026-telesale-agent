import asyncio
from types import SimpleNamespace

from core.asr.schemas import ASRErrorInfo, ASRResult
from core.voice.asr import Heard, LiveASR, clean
from core.voice.config import VoiceConfig
from core.voice.phrases import Phrases, address_of, topic_of
from core.voice.runtime import VoiceRuntime
from core.voice.spoken import to_spoken


# --- spoken text -------------------------------------------------------------------------------------------------
def test_spoken_reads_numbers_tokens_and_drops_markup():
    out = to_spoken("**Giá** AirPure Y: 5.200.000đ, KM còn ạ.\n- giao về [ADDRESS_1]")
    assert "năm triệu hai trăm nghìn" in out
    assert "khuyến mãi" in out and "địa chỉ mình đã cho em" in out
    assert not any(c in out for c in "*[]-\n") and not any(c.isdigit() for c in out)


def test_spoken_masked_number_reads_tail_digits():
    assert to_spoken("số ****6628 ạ") == "số đuôi sáu sáu hai tám ạ"


# --- phrases -------------------------------------------------------------------------------------------------------
def test_hold_names_what_is_checked_and_addresses_the_customer():
    p = Phrases({"honorific": "chị"})
    line = p.hold("con AirPure Y bao nhiêu tiền em")
    assert "giá" in line and "chị" in line
    assert topic_of("còn màu trắng không em") == "stock"
    assert topic_of("đơn của anh giao chưa") == "order"
    assert address_of(None) == "mình"


def test_lines_do_not_repeat_back_to_back():
    p = Phrases(None)
    seen = [p.hold("giá bao nhiêu") for _ in range(4)]
    assert all(a != b for a, b in zip(seen, seen[1:]))


def test_interjection_reassures_or_acknowledges():
    p = Phrases({"honorific": "anh"})
    assert "đang kiểm tra" in p.interjection("alo em ơi lâu vậy")
    assert "ghi nhận" in p.interjection("à lấy màu trắng nha") or "nghe rồi" in p.interjection("lấy 2 cái")


def test_asr_hallucination_is_dropped():
    assert clean("  Cảm ơn các bạn đã theo dõi ") == ""
    assert clean("cho anh hỏi giá ") == "cho anh hỏi giá"


def test_failed_asr_warmup_stays_unloaded_until_success(monkeypatch):
    asr = LiveASR()
    failure = ASRResult(
        status="error", raw_text=None, language=None,
        error=ASRErrorInfo("audio_dependency_missing", "PyAV is required."),
    )
    monkeypatch.setattr(asr.service, "transcribe", lambda _: failure)

    assert asyncio.run(asr.warmup()).error == "audio_dependency_missing"
    assert not asr.loaded

    success = ASRResult(status="success", raw_text="", language="vi")
    monkeypatch.setattr(asr.service, "transcribe", lambda _: success)
    assert asyncio.run(asr.warmup()).error is None
    assert asr.loaded


# --- runtime with fakes -------------------------------------------------------------------------------------------
class FakeASR:
    def __init__(self, texts):
        self.texts = list(texts)
        self.config = VoiceConfig()

    async def transcribe(self, wav):
        return Heard(self.texts.pop(0), 5, 1.0)


class FakeTTS:
    sample_rate = 24000

    def __init__(self):
        self.said = []

    async def stream(self, text):
        self.said.append(text)
        yield b"\x01\x00" * 4

    async def cached(self, text):
        self.said.append(text)
        return b"\x02\x00" * 4


class FakeAgent:
    def __init__(self, replies, delay=0.0):
        self.replies, self.delay, self.calls = list(replies), delay, []

    async def respond_stream(self, session_id, text):
        self.calls.append(text)
        await asyncio.sleep(self.delay)
        for piece in self.replies.pop(0):
            yield piece


def _run(gen):
    async def collect():
        return [e async for e in gen]
    return asyncio.run(collect())


def test_turn_speaks_reply_in_order_and_reports_latency():
    agent, tts = FakeAgent([["Dạ, để em xem thử ạ.", "Giá là 5.200.000đ ạ."]]), FakeTTS()
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=5), asr=FakeASR(["giá bao nhiêu"]), tts=tts)
    rows = []

    async def on_turn(text, reply, ms):
        rows.append((text, reply))
        return {"turn": 1}

    events = _run(rt.turn("s1", b"wav", on_turn=on_turn, speech_end_lag_ms=100))
    kinds = [(e["type"], e.get("kind")) for e in events if e["type"] in ("say", "transcript", "turn", "done")]
    assert kinds == [("transcript", None), ("say", "filler"), ("say", "agent"), ("turn", None), ("done", None)]
    assert tts.said[1] == "Giá là năm triệu hai trăm nghìn ạ."
    assert rows == [("giá bao nhiêu", "Dạ, để em xem thử ạ.Giá là 5.200.000đ ạ.")]
    latency = events[-1]["latency"]
    assert latency["ttfa_ms"] >= 100 and latency["ttfa_content_ms"] >= latency["ttfa_ms"]


def test_agent_reads_the_normalized_transcript_and_the_ui_gets_both():
    agent = FakeAgent([["Dạ vâng ạ."]])
    asr = FakeASR(["giá 5 triệu hai trăm nghìn"])
    asr.config = SimpleNamespace(backend="whisper_cpp")
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=5), asr=asr, tts=FakeTTS())
    heard = next(e for e in _run(rt.turn("s1", b"wav")) if e["type"] == "transcript")
    assert (heard["text"], heard["normalized"]) == ("giá 5 triệu hai trăm nghìn", "giá 5.200.000đ")
    assert agent.calls == ["giá 5.200.000đ"]


def test_slow_turn_says_one_fitted_hold_line():
    agent = FakeAgent([["Dạ còn hàng ạ."]], delay=0.2)
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=0.05), asr=FakeASR(["còn màu trắng không"]), tts=FakeTTS())
    says = [e for e in _run(rt.turn("s1", b"wav")) if e["type"] == "say"]
    assert [s["kind"] for s in says] == ["hold", "agent"]
    assert "hàng" in says[0]["text"] or "kho" in says[0]["text"]


def test_unclear_audio_asks_again_without_calling_the_agent():
    agent = FakeAgent([])
    rt = VoiceRuntime(agent, VoiceConfig(), asr=FakeASR([""]), tts=FakeTTS())
    says = [e for e in _run(rt.turn("s1", b"wav")) if e["type"] == "say"]
    assert [s["kind"] for s in says] == ["unclear"] and agent.calls == []


def test_interjection_is_acknowledged_once_and_becomes_the_next_turn():
    agent = FakeAgent([["Dạ giá 1.000.000đ ạ."], ["Dạ vâng, màu trắng ạ."]], delay=0.2)
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=5), asr=FakeASR(["giá bao nhiêu", "lấy màu trắng nha"]),
                      tts=FakeTTS())

    async def scenario():
        events = []

        async def consume():
            async for e in rt.turn("s1", b"wav"):
                events.append(e)

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.05)
        result = await rt.interject("s1", b"wav2")
        await task
        return events, result

    events, result = asyncio.run(scenario())
    assert result["queued"] and result["ack"]
    says = [e["kind"] for e in events if e["type"] == "say"]
    assert says == ["ack", "agent", "agent"]
    assert agent.calls == ["giá bao nhiêu", "lấy màu trắng nha"]


def test_interjection_without_turn_is_not_queued():
    rt = VoiceRuntime(FakeAgent([]), VoiceConfig(), asr=FakeASR(["alo"]), tts=FakeTTS())
    assert asyncio.run(rt.interject("s1", b"wav"))["queued"] is False


def test_asr_dot_runs_are_stripped():
    assert clean("đúng rồi em địa chỉ đó nhé..................... .") == "đúng rồi em địa chỉ đó nhé"
    assert clean("......") == ""


def test_token_cap_follows_utterance_length():
    from core.voice.asr import LIVE_MAX_NEW_TOKENS, token_cap
    assert token_cap(2.7) == 37 and token_cap(0.3) == 24 and token_cap(60) == LIVE_MAX_NEW_TOKENS


def test_blank_pieces_are_not_spoken():
    agent = FakeAgent([["Dạ vâng ạ.", "\n", "  "]])
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=5), asr=FakeASR(["ok em"]), tts=FakeTTS())
    says = [e["text"] for e in _run(rt.turn("s1", b"wav")) if e["type"] == "say"]
    assert says == ["Dạ vâng ạ."]


# --- barge-in -----------------------------------------------------------------------------------------------------
class CuttableAgent(FakeAgent):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.cut = []

    async def cut_reply(self, session_id, heard):
        self.cut.append(heard)
        return f"{heard} (khách ngắt lời)"


def test_barge_in_stops_speaking_and_stores_what_was_heard():
    agent = CuttableAgent([["Dạ mẫu này.", "Giá là 5.200.000đ ạ.", "Bảo hành hai năm ạ."]])
    rt = VoiceRuntime(agent, VoiceConfig(hold_after_s=5), asr=FakeASR(["giá bao nhiêu"]), tts=FakeTTS())
    rows = []

    async def on_turn(text, reply, ms):
        rows.append(reply)
        return None

    async def scenario():
        says = []
        async for e in rt.turn("s1", b"wav", on_turn=on_turn):
            if e["type"] == "say":
                says.append(e["text"])
                assert await rt.barge("s1", "Dạ mẫu") == {"text": None}  # the running turn stores it
        return says

    assert asyncio.run(scenario()) == ["Dạ mẫu này."]
    assert agent.cut == ["Dạ mẫu"] and rows == ["Dạ mẫu (khách ngắt lời)"]


def test_barge_in_after_the_turn_cuts_the_stored_reply():
    agent = CuttableAgent([])
    rt = VoiceRuntime(agent, VoiceConfig(), asr=FakeASR([]), tts=FakeTTS())
    assert asyncio.run(rt.barge("s1", "Dạ")) == {"text": "Dạ (khách ngắt lời)"}


def test_an_early_transcript_is_used_and_a_failed_one_is_redone():
    runtime = VoiceRuntime(agent=None, asr=FakeASR(["again"]), tts=FakeTTS())

    async def run():
        async def done(heard):
            return heard

        ok = await runtime._hear(b"", asyncio.create_task(done(Heard("early", 900, 1.0))))
        bad = await runtime._hear(b"", asyncio.create_task(done(Heard("", 900, 1.0, "inference_failed"))))
        return ok, bad

    (heard, used), (redone, used_bad) = asyncio.run(run())
    assert used and heard.text == "early" and heard.asr_ms < 900  # only the wait counts
    assert not used_bad and redone.text == "again"
