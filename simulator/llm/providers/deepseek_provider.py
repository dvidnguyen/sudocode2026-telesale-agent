from __future__ import annotations

from config.env import optional_env, required_env
from core.llm.settings import ProviderConfig
from simulator.llm.types import GenerateTextRequest, GenerateTextResult, LLMMessage

DEFAULT_BASE_URL = "https://api.deepseek.com"


class DeepSeekProvider:
    """DeepSeek dùng API tương thích OpenAI Chat Completions, nên tái dùng SDK openai với base_url riêng."""

    provider = "deepseek"

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.model = config.model

        try:
            from openai import OpenAI
        except ImportError as exc:
            raise RuntimeError("Install provider dependency first: pip install openai") from exc

        self._client = OpenAI(
            api_key=required_env(config.api_key_env),
            base_url=optional_env("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL),
            timeout=float(optional_env("SIM_LLM_TIMEOUT_S", "300")),
            max_retries=2,
        )

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        params: dict[str, object] = {
            "model": self.model,
            "messages": _to_chat_messages(request.messages),
            "max_tokens": request.max_output_tokens or self.config.max_output_tokens,
        }
        temperature = request.temperature if request.temperature is not None else self.config.temperature
        if temperature is not None:
            params["temperature"] = temperature

        response = self._client.chat.completions.create(**params)
        text = response.choices[0].message.content if response.choices else ""

        return GenerateTextResult(
            text=text or "",
            provider=self.provider,
            model=self.model,
            raw=response,
        )


def _to_chat_messages(messages: list[LLMMessage]) -> list[dict[str, str]]:
    # Chat Completions của DeepSeek không có role "developer", gộp vào "system".
    return [
        {"role": "system" if message.role == "developer" else message.role, "content": message.content}
        for message in messages
    ]
