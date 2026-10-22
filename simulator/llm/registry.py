from __future__ import annotations

from simulator.config.llm_config import (
    LLMRole,
    ProviderName,
    get_provider_config,
    get_role_provider_sequence,
)
from simulator.llm.providers.deepseek_provider import DeepSeekProvider
from simulator.llm.providers.openai_provider import OpenAIProvider
from simulator.llm.types import LLMClient


def create_llm_client(provider: ProviderName) -> LLMClient:
    config = get_provider_config(provider)
    if provider == "openai":
        return OpenAIProvider(config)
    if provider == "deepseek":
        return DeepSeekProvider(config)
    raise RuntimeError(f"Unsupported provider: {provider}")


def create_role_llm_clients(role: LLMRole) -> list[LLMClient]:
    return [create_llm_client(provider) for provider in get_role_provider_sequence(role)]
