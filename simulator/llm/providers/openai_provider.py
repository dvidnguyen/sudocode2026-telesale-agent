from __future__ import annotations

from config.env import optional_env, required_env
from core.llm.settings import ProviderConfig
from simulator.llm.types import GenerateTextRequest, GenerateTextResult, LLMMessage


class OpenAIProvider:
    provider = "openai"

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.provider = config.provider  # "openai" or "openai2" (second key), shown in logs/run_log.jsonl
        self.model = config.model

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install provider dependency first: pip install openai") from exc

        # Seconds per request; without it a stalled HTTPS read blocks the batch forever (pilot 2026-11-21: 2h40).
        timeout = float(optional_env("SIM_LLM_TIMEOUT_S", "300"))
        self._client = OpenAI(api_key=required_env(config.api_key_env), timeout=timeout, max_retries=2)

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        params: dict[str, object] = {
            "model": self.model,
            "input": _to_openai_input(request.messages),
            "max_output_tokens": _max_tokens(request, self.config),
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


def _reasoning(config: ProviderConfig) -> bool:
    """OPENAI_TEMPERATURE set empty marks a reasoning model (gpt-6-luna): it rejects temperature and spends tokens thinking."""
    return config.temperature is None


def _temperature(request: GenerateTextRequest, config: ProviderConfig) -> float | None:
    if _reasoning(config):
        return None
    return request.temperature if request.temperature is not None else config.temperature


def _max_tokens(request: GenerateTextRequest, config: ProviderConfig) -> int:
    """The request's cap; a reasoning model gets at least the config cap (a 300-token cap leaves no room to answer)."""
    asked = request.max_output_tokens or config.max_output_tokens
    return max(asked, config.max_output_tokens) if _reasoning(config) else asked
