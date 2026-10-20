from __future__ import annotations

from telesale_sim.config.env import required_env
from telesale_sim.config.llm_config import ProviderConfig
from telesale_sim.llm.types import GenerateTextRequest, GenerateTextResult, LLMMessage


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
        params: dict[str, object] = {
            "model": self.model,
            "input": _to_openai_input(request.messages),
            "max_output_tokens": request.max_output_tokens or self.config.max_output_tokens,
        }
        # Không gửi temperature=None: SDK sẽ gửi null và model reasoning có thể từ chối tham số này.
        temperature = _temperature(request, self.config)
        if temperature is not None:
            params["temperature"] = temperature

        response = self._client.responses.create(**params)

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
                    # Responses API: lượt assistant (dùng khi retry JSON) phải là output_text.
                    "type": "output_text" if message.role == "assistant" else "input_text",
                    "text": message.content,
                }
            ],
        }
        for message in messages
    ]


def _temperature(request: GenerateTextRequest, config: ProviderConfig) -> float | None:
    return request.temperature if request.temperature is not None else config.temperature
