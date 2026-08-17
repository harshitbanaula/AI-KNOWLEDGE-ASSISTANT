"""
Groq provider. Same contract as GeminiProvider — this is what the router
falls back to when Gemini fails.
"""

from langchain_core.messages import BaseMessage
from langchain_groq import ChatGroq

from app.config.settings import settings
from app.services.llm.providers.base import BaseLLMProvider


class GroqProvider(BaseLLMProvider):
    name = "groq"

    def __init__(self):
        self._model = ChatGroq(
            model=settings.GROQ_MODEL,
            api_key=settings.GROQ_API_KEY,
            temperature=0.2,
        )

    def generate(self, messages: list[BaseMessage]) -> str:
        response = self._model.invoke(messages)
        return response.content