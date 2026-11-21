"""Runtime config: the observer role can run on another model than the agent."""

from __future__ import annotations

def test_the_observer_can_run_on_another_provider_than_the_agent(monkeypatch):
    """The observer labels the turn HR / RQR / CCR come from: it must be settable apart from the agent."""
    from core.llm import factory as llm
    from core.llm.runtime import RuntimeConfig

    monkeypatch.setenv("HARNESS_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("HARNESS_OBSERVER_PROVIDER", "")  # set (empty), not deleted: load_env_file would re-read .env
    monkeypatch.setenv("HARNESS_OBSERVER_MODEL", "")
    assert llm.observer_is_agent() and RuntimeConfig.from_env().roles["observer"] == RuntimeConfig.from_env().roles["agent"]

    monkeypatch.setenv("HARNESS_OBSERVER_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    assert llm.observer_choice() == ("deepseek", "deepseek-v4-flash") and not llm.observer_is_agent()
    roles = RuntimeConfig.from_env().roles
    assert roles["observer"].label() == "deepseek/deepseek-v4-flash" and roles["agent"].label() == "openai/gpt-4.1-mini"
    assert roles["extractor"].label() == roles["agent"].label()  # only the observer moves

    monkeypatch.setenv("HARNESS_OBSERVER_MODEL", "deepseek-v4-pro")
    assert llm.observer_label() == "deepseek/deepseek-v4-pro"
