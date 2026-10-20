from __future__ import annotations

from telesale_sim.config.env import required_env
from telesale_sim.config.llm_config import ProviderConfig
from telesale_sim.llm.types import GenerateTextRequest, GenerateTextResult, LLMMessage


class GeminiProvider:
    provider = "gemini"

    def __init__(self, config: ProviderConfig):
        self.config = config
        self.model = config.model

        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError("Install provider dependency first: pip install google-genai") from exc

        self._genai = genai
        self._client = genai.Client(api_key=required_env(config.api_key_env))

    def generate_text(self, request: GenerateTextRequest) -> GenerateTextResult:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self.model,
            contents=_to_gemini_contents(request.messages),
            config=types.GenerateContentConfig(
                system_instruction=_to_gemini_system_instruction(request.messages),
                temperature=_temperature(request, self.config),
                max_output_tokens=request.max_output_tokens or self.config.max_output_tokens,
            ),
        )

        return GenerateTextResult(
            text=getattr(response, "text", "") or "",
            provider=self.provider,
            model=self.model,
            raw=response,
        )


def _to_gemini_system_instruction(messages: list[LLMMessage]) -> str:
    return "\n\n".join(
        f"[{message.role}]\n{message.content}"
        for message in messages
        if message.role in {"system", "developer"}
    )


def _to_gemini_contents(messages: list[LLMMessage]) -> str:
    conversational = [
        f"{message.role.upper()}:\n{message.content}"
        for message in messages
        if message.role in {"user", "assistant"}
    ]
    if conversational:
        return "\n\n".join(conversational)
    return "Generate the next simulator turn from the system instruction."


def _temperature(request: GenerateTextRequest, config: ProviderConfig) -> float | None:
    return request.temperature if request.temperature is not None else config.temperature
