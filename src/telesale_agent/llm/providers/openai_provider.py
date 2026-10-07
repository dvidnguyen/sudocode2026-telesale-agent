from __future__ import annotations

from telesale_agent.config.env import required_env
from telesale_agent.config.llm_config import ProviderConfig
from telesale_agent.llm.types import GenerateTextRequest, GenerateTextResult, LLMMessage


class OpenAIProvider:
    provider = "openai"

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.model = config.model

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install provider dependency first: pip install openai") from exc

        self._client = OpenAI(api_key=required_env(config.api_key_env))

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        response = self._client.responses.create(
            model=self.model,
            input=_to_openai_input(request.messages),
            temperature=request.temperature or self.config.temperature,
            max_output_tokens=request.max_output_tokens or self.config.max_output_tokens,
        )

        return GenerateTextResult(
            text=getattr(response, "output_text", "") or "",
            provider=self.provider,
            model=self.model,
            raw=response,
        )


def _to_openai_input(messages: list[LLMMessage]) -> list[dict[str, object]]:
    return [
        {
            "role": message.role,
            "content": [
                {
                    "type": "input_text",
                    "text": message.content,
                }
            ],
        }
        for message in messages
    ]
