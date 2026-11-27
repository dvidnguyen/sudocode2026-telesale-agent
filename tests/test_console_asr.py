"""Test Console ASR picker: it names the backend that is really running."""

from __future__ import annotations

from types import SimpleNamespace

from core.asr.config import ASRConfig
from gateway import console_routes


def test_whisper_cpp_is_listed_and_current(monkeypatch):
    monkeypatch.setenv("ASR_BACKEND", "whisper_cpp")
    runtime = SimpleNamespace(asr=SimpleNamespace(config=ASRConfig.from_env({"ASR_BACKEND": "whisper_cpp"}), loaded=True))
    monkeypatch.setattr(console_routes, "voice_runtime", lambda request: runtime)
    state = console_routes._asr_state(None)
    assert state["current"] == "whisper_cpp"
    assert [o["id"] for o in state["options"]] == ["whisper_cpp", "whisper_turbo"]


def test_whisper_cpp_is_not_offered_on_a_machine_without_it(monkeypatch):
    monkeypatch.delenv("ASR_BACKEND", raising=False)
    assert [o["id"] for o in console_routes._asr_options()] == ["whisper_turbo"]
