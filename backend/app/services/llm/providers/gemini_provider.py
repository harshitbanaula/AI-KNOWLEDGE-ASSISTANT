"""
Gemini provider. Thin wrapper around langchain-google-genai's chat model —
all it does is implement the BaseLLMProvider contract so the router can
treat it identically to any other provider.
"""

from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.config.settings import settings
from app.services.llm.providers.base import BaseLLMProvider


class GeminiProvider(BaseLLMProvider):
    name = "gemini"

    def __init__(self):
        self._model = ChatGoogleGenerativeAI(
            model=settings.GEMINI_MODEL,
            google_api_key=settings.GEMINI_API_KEY,
            temperature=0.2,
        )

    def generate(self, messages: list[BaseMessage]) -> str:
        response = self._model.invoke(messages)
        return response.content