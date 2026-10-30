"""Model cho node agent."""

from __future__ import annotations

from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI

from config.env import load_env_file, optional_env, required_env
from config.llm_config import get_provider_config


def build_model() -> BaseChatModel:
    """DeepSeek qua API tương thích OpenAI, cấu hình như simulator (`DEEPSEEK_*` trong .env)."""
    load_env_file()
    cfg = get_provider_config("deepseek")
    return ChatOpenAI(
        model=cfg.model,
        api_key=required_env(cfg.api_key_env),
        base_url=optional_env("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        temperature=cfg.temperature,
        max_tokens=cfg.max_output_tokens,
    )
