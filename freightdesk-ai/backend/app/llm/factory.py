"""
LLM provider factory.

Returns the configured provider based on LLM_PROVIDER setting.
Instantiated once at startup and reused for the lifetime of the app.
"""
from __future__ import annotations

from app.core.config import settings
from app.core.logging_config import get_logger
from app.llm.base import LLMProvider

log = get_logger(__name__)

_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _provider
    if _provider is not None:
        return _provider

    provider = settings.llm_provider

    if provider == "gemini":
        from app.llm.gemini_provider import GeminiProvider  # noqa: PLC0415
        _provider = GeminiProvider()
    elif provider == "openai":
        from app.llm.openai_provider import OpenAICompatibleProvider  # noqa: PLC0415
        _provider = OpenAICompatibleProvider(local=False)
    elif provider == "local":
        from app.llm.openai_provider import OpenAICompatibleProvider  # noqa: PLC0415
        _provider = OpenAICompatibleProvider(local=True)
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")

    log.info("llm_provider_selected", provider=_provider.provider_name)
    return _provider
