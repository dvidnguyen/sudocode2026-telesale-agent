"""eval.runners.run_scenarios.stored_runtime: HARNESS_RUNTIME=<file> builds the deployed config and mirrors the env."""

import json

import pytest

from eval.runners.run_scenarios import stored_runtime


def test_env_mode_returns_none(monkeypatch):
    monkeypatch.setenv("HARNESS_RUNTIME", "env")
    assert stored_runtime() is None


def test_file_mode_matches_committed_config(monkeypatch):
    monkeypatch.setenv("HARNESS_RUNTIME", "config/runtime.json")
    for k in ("HARNESS_OBSERVER_MODEL", "HARNESS_JUDGE_APPROVE"):
        monkeypatch.delenv(k, raising=False)
    cfg = stored_runtime()
    saved = json.load(open("config/runtime.json", encoding="utf-8"))
    assert cfg.roles["observer"].model == saved["roles"]["observer"]["model"]
    assert cfg.judge.approve == saved["roles"]["judge"]["approve"]
    import os
    assert os.environ["HARNESS_OBSERVER_MODEL"] == cfg.roles["observer"].model
    assert os.environ["HARNESS_JUDGE_APPROVE"] == cfg.judge.approve


def test_missing_file_stops(monkeypatch):
    monkeypatch.setenv("HARNESS_RUNTIME", "config/nope.json")
    with pytest.raises(SystemExit):
        stored_runtime()
