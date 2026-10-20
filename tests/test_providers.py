from __future__ import annotations

import unittest

from telesale_sim.llm.providers.deepseek_provider import _to_chat_messages
from telesale_sim.llm.providers.openai_provider import _to_openai_input
from telesale_sim.llm.types import LLMMessage

MESSAGES = [
    LLMMessage("system", "s"),
    LLMMessage("developer", "d"),
    LLMMessage("user", "u"),
    LLMMessage("assistant", "a"),
]


class ProviderMessageTest(unittest.TestCase):
    def test_deepseek_maps_developer_to_system(self) -> None:
        self.assertEqual([m["role"] for m in _to_chat_messages(MESSAGES)], ["system", "system", "user", "assistant"])

    def test_openai_assistant_turn_uses_output_text(self) -> None:
        types = [item["content"][0]["type"] for item in _to_openai_input(MESSAGES)]
        self.assertEqual(types, ["input_text", "input_text", "input_text", "output_text"])


if __name__ == "__main__":
    unittest.main()
