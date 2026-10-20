from __future__ import annotations

from telesale_sim.config.llm_config import (
    LLMRole,
    ProviderName,
    get_provider_config,
    get_role_provider_sequence,
)
from telesale_sim.llm.providers.deepseek_provider import DeepSeekProvider
from telesale_sim.llm.providers.gemini_provider import GeminiProvider
from telesale_sim.llm.providers.openai_provider import OpenAIProvider
from telesale_sim.llm.types import LLMClient


def create_llm_client(provider: ProviderName) -> LLMClient:
    config = get_provider_config(provider)
    if provider == "openai":
        return OpenAIProvider(config)
    if provider == "deepseek":
        return DeepSeekProvider(config)
    if provider == "gemini":
        return GeminiProvider(config)
    raise RuntimeError(f"Unsupported provider: {provider}")


def create_role_llm_clients(role: LLMRole) -> list[LLMClient]:
    return [create_llm_client(provider) for provider in get_role_provider_sequence(role)]
