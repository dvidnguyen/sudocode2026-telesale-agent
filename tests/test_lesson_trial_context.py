"""Replay uses the source call date, without touching live agent state or business data."""
from types import SimpleNamespace

import pytest
from langchain_core.messages import AIMessage

from core.backoffice.improve import lesson_experiments as experiments


@pytest.mark.parametrize("on", ["2026-09-30", "2026-10-01"])
async def test_both_trial_sides_keep_the_original_promotion_date(monkeypatch, on):
    import app

    started = []

    class Agent:
        def __init__(self, *args, **kwargs):
            self.graph = SimpleNamespace(aget_state=self.state)

        async def start_call(self, session, identity, date):
            started.append(date)

        async def respond(self, session, query):
            return "Dạ em đã nghe nhu cầu của mình."

        async def end_call(self, session):
            pass

        async def state(self, config):
            return SimpleNamespace(values={"messages": [AIMessage("Dạ em đã nghe nhu cầu của mình.")]})

        async def _join(self, session):
            pass

        def _config(self, session):
            return {}

        def close(self):
            pass

    monkeypatch.setattr(app, "CallAgent", Agent)
    monkeypatch.setattr(experiments, "build_model", lambda *args: object())
    row = {"id": "L-date", "version": 1, "lesson": "Hỏi nhu cầu trước khi giới thiệu mẫu khác.",
           "objection": "dat_qua", "replay": {"on": on, "question": "Giá cao quá", "prefix": []}}
    result = await experiments.compare(row, SimpleNamespace(provider="fixture", model="fixture"), None)
    assert len(result["cases"]) == 3
    assert started == [on] * 6
