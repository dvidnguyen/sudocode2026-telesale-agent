"""Deterministic fixtures, explicitly labelled as mock rather than BTC retrieval."""

import json
import re
from datetime import date
from importlib.resources import files

from AgentHarness.rag.models import RetrievedChunk, RetrieveResult


class MockRag:
    def __init__(self):
        data = json.loads(
            files("AgentHarness.rag")
            .joinpath("fixtures.json")
            .read_text(encoding="utf-8")
        )
        self.fixtures = [
            (
                re.compile(item["pattern"], re.I),
                RetrievedChunk.model_validate(
                    {key: value for key, value in item.items() if key != "pattern"}
                ),
            )
            for item in data
        ]

    async def retrieve(self, query: str, on: str) -> dict:
        today = date.fromisoformat(on)
        if re.search(r"giá nhập|nhà cung cấp", query, re.I):
            result = RetrieveResult(
                abstained=True, reason="restricted", mock=True, on=today
            )
        elif re.search(r"chính sách cũ|14 ngày", query, re.I):
            old = RetrievedChunk(
                chunk_id="MOCK-DT-OLD",
                text="Fixture chính sách cũ, không dùng để trả lời hiện tại.",
                source="fixture://policy/old",
                version="2026-06",
                valid_from=date(2026, 6, 1),
                valid_to=date(2026, 9, 30),
                outdated=True,
            )
            result = RetrieveResult(
                chunks=[old], abstained=True, reason="outdated", mock=True, on=today
            )
        else:
            matches = [
                chunk for pattern, chunk in self.fixtures if pattern.search(query)
            ]
            usable = [chunk for chunk in matches if chunk.usable_on(today)]
            result = RetrieveResult(
                chunks=usable,
                abstained=not usable,
                reason=None if usable else "not_effective" if matches else "not_found",
                mock=True,
                on=today,
            )
        return result.model_dump(mode="json")
