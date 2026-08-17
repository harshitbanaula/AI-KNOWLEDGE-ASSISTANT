"""
Business logic for chat. `send_message` now runs the real pipeline:
retrieve relevant chunks -> build a grounded prompt (with conversation
history for continuity) -> generate via the LLM router -> persist the
answer with its citations. If retrieval finds nothing relevant, we skip
the LLM call entirely and return a fixed "no relevant info" message —
cheaper and more honest than asking the LLM to answer from nothing.
"""

import uuid

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundException
from app.models.chat import ChatSession, Message, MessageRole
from app.repositories.chat_repository import ChatRepository
from app.services.llm.router.llm_router import llm_router
from app.services.rag.prompts.rag_prompt import build_no_context_message, build_system_prompt
from app.services.rag.retrievers.retriever import retrieve_context

# How many prior messages to include as conversation history in the prompt.
# Bounds prompt size; 10 messages = 5 user/assistant exchanges of context.
HISTORY_WINDOW = 10


class ChatService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.chat_repo = ChatRepository(db)

    async def list_sessions(self, user_id: uuid.UUID) -> list[ChatSession]:
        return await self.chat_repo.list_sessions(user_id)

    async def get_session(self, session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
        session = await self.chat_repo.get_session_with_messages(session_id, user_id)
        if session is None:
            raise NotFoundException("Chat session not found")
        return session

    async def delete_session(self, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
        session = await self.chat_repo.get_session(session_id, user_id)
        if session is None:
            raise NotFoundException("Chat session not found")
        await self.chat_repo.delete_session(session)

    async def send_message(
        self,
        user_id: uuid.UUID,
        session_id: uuid.UUID | None,
        content: str,
        document_ids: list[uuid.UUID] | None = None,
    ) -> tuple[uuid.UUID, Message, Message]:
        if session_id is None:
            title = content[:50] + ("..." if len(content) > 50 else "")
            session = await self.chat_repo.create_session(user_id, title=title)
            history: list[Message] = []
        else:
            session = await self.chat_repo.get_session_with_messages(session_id, user_id)
            if session is None:
                raise NotFoundException("Chat session not found")
            history = session.messages[-HISTORY_WINDOW:]

        user_message = await self.chat_repo.add_message(session.id, MessageRole.USER, content)

        context_blocks, citations = retrieve_context(
            query=content, user_id=user_id, document_ids=document_ids
        )

        if not context_blocks:
            assistant_reply = build_no_context_message()
            assistant_citations = None
        else:
            messages = [SystemMessage(content=build_system_prompt(context_blocks))]
            for past in history:
                if past.role == MessageRole.USER:
                    messages.append(HumanMessage(content=past.content))
                else:
                    messages.append(AIMessage(content=past.content))
            messages.append(HumanMessage(content=content))

            assistant_reply = llm_router.generate(messages)
            assistant_citations = citations

        assistant_message = await self.chat_repo.add_message(
            session.id, MessageRole.ASSISTANT, assistant_reply, citations=assistant_citations
        )

        await self.chat_repo.touch_session(session)

        return session.id, user_message, assistant_message