"""One voice turn: utterance → ASR → `CallAgent.respond_stream` → spoken text → TTS audio, as a stream of events.

Turn-taking is half-duplex by default: the client's VAD ends the customer's turn and the client does not listen while
the agent's audio plays. With barge-in on (headset), the client stops its audio when the customer speaks over the
agent and calls `barge` with what was heard: nothing more is spoken and the stored reply is cut to that part. While the agent is still working (no reply audio yet), the customer may speak: that
utterance is transcribed, answered with one short line fitted to it, and sent to the agent right after the
current turn (`interject`). Events (dicts, `type`):

    transcript  {text, asr_ms, audio_s}          what the ASR heard (text "" = unclear)
    say         {text, kind}                     a line about to be spoken; kind agent | filler | hold | ack | pickup | unclear
    audio       {pcm: base64 s16le mono, sr}     audio of the last `say`, in order
    tts_error   {message}                        TTS down: the call goes on in text
    turn        {row}                            the agent turn was stored (from the caller's `on_turn`)
    done        {latency}                        end of the request
"""

from __future__ import annotations

import asyncio
import base64
import time
from collections import deque
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field, replace

from core.agent.normalize import normalize_text
from core.agent.prompts import FILLERS
from core.voice.asr import Heard
from core.voice.contracts import ASR, TTS
from adapters import factory
from core.voice.config import VoiceConfig
from core.voice.phrases import Phrases
from core.voice.spoken import to_spoken
from core.voice.tts import TTSUnavailable

OnTurn = Callable[[str, str, int], Awaitable[dict | None]]  # (customer text, reply text, total ms) → trace row
_FILLERS = {f.strip() for f in FILLERS}


@dataclass
class _Line:
    kind: str
    text: str


class _SpeakQueue:
    """Lines waiting to be spoken, in order; an acknowledgement may jump the queue."""

    def __init__(self) -> None:
        self._items: deque[_Line] = deque()
        self._closed = False
        self._changed = asyncio.Event()

    def put(self, line: _Line, front: bool = False) -> None:
        (self._items.appendleft if front else self._items.append)(line)
        self._changed.set()

    def close(self) -> None:
        self._closed = True
        self._changed.set()

    async def get(self) -> _Line | None:
        while not self._items:
            if self._closed:
                return None
            self._changed.clear()
            await self._changed.wait()
        return self._items.popleft()


@dataclass
class _Active:
    """The turn in progress of one call."""

    queue: _SpeakQueue = field(default_factory=_SpeakQueue)
    pending: list[str] = field(default_factory=list)  # utterances heard during the turn, answered next
    content_started: bool = False  # the reply itself is being spoken: no more acknowledgements
    acked: bool = False
    barged: str | None = None  # what the customer had heard when they interrupted; None = not interrupted


@dataclass
class _Call:
    phrases: Phrases
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    active: _Active | None = None


class VoiceRuntime:
    def __init__(self, agent, config: VoiceConfig | None = None, asr: ASR | None = None,
                 tts: TTS | None = None) -> None:
        self.agent = agent
        self.config = config or VoiceConfig.from_env()
        self.asr = asr or factory.asr()
        self.tts = tts or factory.tts(self.config)
        self._calls: dict[str, _Call] = {}

    def _call(self, session_id: str, customer: dict | None) -> _Call:
        call = self._calls.setdefault(session_id, _Call(Phrases(customer)))
        if customer:
            call.phrases.customer = customer  # identified mid-call: address them properly from now on
        return call

    def forget(self, session_id: str) -> None:
        self._calls.pop(session_id, None)

    # --- speaking ---------------------------------------------------------------------------------------------
    async def _speak(self, line: _Line, marks: dict, t0: float, tts_ok: list[bool]) -> AsyncIterator[dict]:
        yield {"type": "say", "text": line.text, "kind": line.kind}
        spoken = to_spoken(line.text, self.config.dialect)
        if not spoken or not tts_ok[0]:
            return
        try:
            if line.kind in {"pickup", "hold", "ack", "unclear", "filler"}:
                chunks = [await self.tts.cached(spoken)]
            else:
                chunks = self.tts.stream(spoken)
            async for pcm in _aiter(chunks):
                now = round((time.perf_counter() - t0) * 1000)
                marks.setdefault("first_audio_ms", now)
                if line.kind == "agent":
                    marks.setdefault("first_content_audio_ms", now)
                yield {"type": "audio", "pcm": base64.b64encode(pcm).decode(), "sr": self.tts.sample_rate}
        except TTSUnavailable as exc:
            tts_ok[0] = False
            yield {"type": "tts_error", "message": str(exc)}

    async def say(self, session_id: str, kind: str, customer: dict | None = None) -> AsyncIterator[dict]:
        """A harness line on its own (pickup when the call connects)."""
        call = self._call(session_id, customer)
        text = call.phrases.pickup() if kind == "pickup" else call.phrases.unclear()
        t0, marks = time.perf_counter(), {}
        async for event in self._speak(_Line(kind, text), marks, t0, [True]):
            yield event
        yield {"type": "done", "latency": marks}

    def listen_early(self, wav: bytes) -> asyncio.Task:
        """Start transcribing a turn that may be over; pass the task to `turn` if nothing more was said."""
        return asyncio.create_task(self.asr.transcribe(wav))

    async def _hear(self, wav: bytes, early: asyncio.Task | None) -> tuple[Heard, bool]:
        """(transcript, whether the early one was used). `asr_ms` = time waited from here."""
        if early is not None:
            started = time.perf_counter()
            try:
                heard = await early
            except Exception:
                heard = None
            if heard is not None and not heard.error:
                return replace(heard, asr_ms=round((time.perf_counter() - started) * 1000)), True
        return await self.asr.transcribe(wav), False

    def normalized(self, text: str) -> str:
        """An ASR transcript in the form the agent reads (numbers, phones, product names)."""
        return normalize_text(text, getattr(self.asr.config, "backend", None)) if text else ""

    # --- a customer turn --------------------------------------------------------------------------------------
    async def turn(self, session_id: str, wav: bytes, *, customer: dict | None = None, on_turn: OnTurn | None = None,
                   speech_end_lag_ms: int = 0, early: asyncio.Task | None = None) -> AsyncIterator[dict]:
        """The customer's utterance → events until the agent has said everything (and any queued interjection)."""
        call = self._call(session_id, customer)
        t0 = time.perf_counter()
        async with call.lock:
            heard, used_early = await self._hear(wav, early)
            yield {"type": "transcript", "text": heard.text, "normalized": self.normalized(heard.text),
                   "asr_ms": heard.asr_ms, "audio_s": round(heard.audio_s, 2),
                   **({"error": heard.error} if heard.error else {})}
            marks: dict = {"asr_ms": heard.asr_ms, **({"asr_early": True} if used_early else {})}
            tts_ok = [True]
            if not heard.text:
                async for event in self._speak(_Line("unclear", call.phrases.unclear()), marks, t0, tts_ok):
                    yield event
                yield {"type": "done", "latency": _latency(marks, speech_end_lag_ms)}
                return
            active = call.active = _Active()
            texts = [heard.text]
            try:
                while texts:
                    text = " ".join(texts)
                    turn_t0 = time.perf_counter()
                    producer = asyncio.create_task(self._produce(session_id, self.normalized(text), active, call.phrases))
                    reply: list[str] = []
                    while (line := await active.queue.get()) is not None:
                        if active.barged is not None:
                            continue  # interrupted: the graph runs to its end, nothing more is spoken
                        if line.kind == "agent":
                            active.content_started = True
                        if line.kind in {"agent", "filler"}:
                            reply.append(line.text)
                        async for event in self._speak(line, marks, t0, tts_ok):
                            if active.barged is not None:
                                break
                            yield event
                    await producer  # re-raises a failure of the agent turn
                    if active.barged is not None:
                        stored = await self.agent.cut_reply(session_id, active.barged)
                        reply = [stored] if stored else reply
                    if on_turn is not None:
                        row = await on_turn(text, "".join(reply).strip(), round((time.perf_counter() - turn_t0) * 1000))
                        if row is not None:
                            yield {"type": "turn", "row": row}
                    # utterances heard meanwhile become the next turn; no await between this read and the reset
                    texts, active.pending = active.pending, []
                    if texts:
                        yield {"type": "transcript", "text": " ".join(texts), "queued": True}
                        active.queue, active.content_started, active.acked, active.barged = _SpeakQueue(), False, False, None
            finally:
                call.active = None
            yield {"type": "done", "latency": _latency(marks, speech_end_lag_ms)}

    async def _produce(self, session_id: str, text: str, active: _Active, phrases: Phrases) -> None:
        """Agent pieces into the speak queue; one fitted "please wait" if nothing came for `hold_after_s`."""
        queue = active.queue
        stream = self.agent.respond_stream(session_id, text)
        try:
            first = asyncio.ensure_future(anext(stream))
            done, _ = await asyncio.wait({first}, timeout=self.config.hold_after_s)
            if not done and not active.acked:
                active.acked = True  # one harness line per turn
                queue.put(_Line("hold", phrases.hold(text)))
            try:
                piece = await first
            except StopAsyncIteration:
                return
            if piece.strip():  # a bare "\n" marks a guard replacement in chat: nothing to say
                queue.put(_line(piece))
            async for piece in stream:
                if piece.strip():
                    queue.put(_line(piece))
        finally:
            queue.close()

    async def interject(self, session_id: str, wav: bytes) -> dict:
        """The customer spoke while a turn is in progress. Returns {queued, text, ack}; queued False = no turn
        in progress any more, the client sends the utterance as a normal turn instead."""
        call = self._calls.get(session_id)
        heard = await self.asr.transcribe(wav)
        active = call.active if call else None
        if active is None or not heard.text:
            return {"queued": False, "text": heard.text, "ack": None}
        active.pending.append(heard.text)
        ack = None
        if not active.content_started and not active.acked:
            active.acked = True
            ack = call.phrases.interjection(heard.text)
            active.queue.put(_Line("ack", ack), front=True)
        return {"queued": True, "text": heard.text, "ack": ack}

    async def barge(self, session_id: str, heard: str) -> dict:
        """The customer spoke over the agent. `heard` = the agent text already played. While the turn still runs, it is
        told to stop speaking and cuts the reply itself; afterwards the stored reply is cut here. Returns {"text"}:
        the reply kept, None when the running turn will store it."""
        call = self._calls.get(session_id)
        if call and call.active is not None:
            call.active.barged = heard
            return {"text": None}
        return {"text": await self.agent.cut_reply(session_id, heard)}

    async def health(self) -> dict:
        return {"asr": {"backend": self.asr.config.backend, "model": self.asr.config.model_name,
                        "device": self.asr.config.device, "loaded": self.asr.loaded},
                "tts": {"url": self.config.tts_url, "voice": self.config.tts_voice, **await self.tts.health()}}


def _line(piece: str) -> _Line:
    return _Line("filler" if piece.strip() in _FILLERS else "agent", piece)


def _latency(marks: dict, lag_ms: int) -> dict:
    """Server marks are from the request; TTFA adds the client's lag between end of speech and the request."""
    out = dict(marks, speech_end_lag_ms=lag_ms)
    for key, name in (("first_audio_ms", "ttfa_ms"), ("first_content_audio_ms", "ttfa_content_ms")):
        if key in marks:
            out[name] = marks[key] + lag_ms
    return out


async def _aiter(chunks):
    if isinstance(chunks, list):
        for c in chunks:
            yield c
    else:
        async for c in chunks:
            yield c
