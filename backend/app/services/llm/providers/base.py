"""
Common interface every LLM provider implements. The router (and everything
above it — ChatService, prompts) only ever talks to this interface, never
to ChatGoogleGenerativeAI or ChatGroq directly. That's what makes
"switching providers requires no code changes" true: add a new provider
by writing one class here, nothing else changes.
"""

from abc import ABC, abstractmethod

from langchain_core.messages import BaseMessage


class BaseLLMProvider(ABC):
    name: str

    @abstractmethod
    def generate(self, messages: list[BaseMessage]) -> str:
        """Sends the message list to the LLM and returns the generated text.
        Raises on any failure — the router decides what to do about it."""
        raise NotImplementedError