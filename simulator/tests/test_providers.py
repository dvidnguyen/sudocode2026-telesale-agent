from __future__ import annotations

import unittest

from simulator.llm.providers.deepseek_provider import _to_chat_messages
from config.llm_config import ProviderConfig
from simulator.llm.providers.openai_provider import _max_tokens, _temperature, _to_openai_input
from simulator.llm.types import GenerateTextRequest
from simulator.llm.types import LLMMessage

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


class ReasoningModelTest(unittest.TestCase):
    def test_reasoning_model_gets_no_temperature_and_room_to_think(self) -> None:
        request = GenerateTextRequest(role="customer", messages=MESSAGES, temperature=0, max_output_tokens=300)
        luna = ProviderConfig("openai", "K", "gpt-6-luna", None, 8000)
        mini = ProviderConfig("openai", "K", "gpt-4.1-mini", 0.3, 2000)
        self.assertEqual((_temperature(request, luna), _max_tokens(request, luna)), (None, 8000))
        self.assertEqual((_temperature(request, mini), _max_tokens(request, mini)), (0, 300))


if __name__ == "__main__":
    unittest.main()
