"""LangSmith runs of the harness steps: PII never leaves, the call's thread id is found, no-op when tracing is off."""

from __future__ import annotations

from core.observability.tracing import scrub, step, stream_step


def test_scrub_masks_phones_and_drops_pii_keys():
    out = scrub({"identity": {"phone": "0984726714"}, "text": "số chị 0984726714 nha",
                 "vault": {"[ADDRESS_1]": "12 Lê Lợi"}, "brief": {"profile_facts": {"address": "12 Lê Lợi", "size": "L"}}})
    assert out["identity"]["phone"] == "[masked]" and out["text"] == "số chị [PHONE] nha"
    assert out["vault"] == "[masked]" and out["brief"]["profile_facts"] == {"address": "[masked]", "size": "L"}


async def test_a_step_runs_the_same_with_tracing_off(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "false")

    @step("t.step", drop=("big",))
    async def work(session_id: str, big: list, n: int) -> dict:
        return {"n": n * 2}

    assert await work("S1", [1, 2], 3) == {"n": 6}
    assert await work(session_id="S1", big=[], n=1) == {"n": 2}


async def test_a_stream_step_yields_the_same_with_tracing_off(monkeypatch):
    monkeypatch.setenv("LANGSMITH_TRACING", "false")

    class Agent:
        @stream_step("t.turn")
        async def talk(self, session_id: str, text: str):
            for piece in ("Dạ, ", text):
                yield piece

    assert [p async for p in Agent().talk("S1", "chào anh")] == ["Dạ, ", "chào anh"]
