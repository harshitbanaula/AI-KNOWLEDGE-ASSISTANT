"""
Routes generation requests to the configured primary provider, and
automatically retries with the other provider on any failure (rate
limit, timeout, 5xx, auth issue, etc.) — the caller never needs to know
which provider actually answered. If both fail, raises LLMProviderException
so the API returns a clean 503 instead of a raw stack trace.

Provider instances are created lazily and cached — a missing API key for
a provider you never use should never crash the app at import time.
"""

import logging
from functools import lru_cache

from langchain_core.messages import BaseMessage

from app.config.settings import settings
from app.core.exceptions import LLMProviderException
from app.services.llm.providers.base import BaseLLMProvider
from app.services.llm.providers.gemini_provider import GeminiProvider
from app.services.llm.providers.groq_provider import GroqProvider

logger = logging.getLogger(__name__)

_PROVIDER_CLASSES: dict[str, type[BaseLLMProvider]] = {
    "gemini": GeminiProvider,
    "groq": GroqProvider,
}


@lru_cache
def _get_provider(name: str) -> BaseLLMProvider:
    return _PROVIDER_CLASSES[name]()


class LLMRouter:
    def __init__(self):
        self.primary_name = settings.PRIMARY_LLM_PROVIDER
        self.secondary_name = "groq" if self.primary_name == "gemini" else "gemini"

    def generate(self, messages: list[BaseMessage]) -> str:
        try:
            provider = _get_provider(self.primary_name)
            return provider.generate(messages)
        except Exception as primary_error:
            logger.warning(
                "Primary LLM provider '%s' failed (%s), failing over to '%s'",
                self.primary_name, primary_error, self.secondary_name,
            )
            try:
                provider = _get_provider(self.secondary_name)
                return provider.generate(messages)
            except Exception as secondary_error:
                logger.error(
                    "Secondary LLM provider '%s' also failed: %s",
                    self.secondary_name, secondary_error,
                )
                raise LLMProviderException(
                    "All LLM providers are currently unavailable. Please try again shortly."
                ) from secondary_error


llm_router = LLMRouter()