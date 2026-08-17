"""
Sits between ChatService and the raw Chroma similarity search: turns
retrieved chunks into (a) formatted context blocks the LLM can read with
clear source labels, and (b) a structured citations list the API returns
to the frontend so it can show "Source: filename, page 3" next to the answer.
"""

import uuid

from app.config.settings import settings
from app.services.rag.vectorstore import chroma_store


def retrieve_context(
    query: str,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID] | None = None,
    k: int | None = None,
) -> tuple[list[str], list[dict]]:
    """
    Returns (context_blocks, citations).
    context_blocks: formatted strings ready to drop into the system prompt.
    citations: structured metadata for the API response / stored on the Message.
    """
    chunks = chroma_store.similarity_search(
        query, user_id=user_id, document_ids=document_ids, k=k or settings.DEFAULT_TOP_K
    )

    context_blocks = []
    citations = []
    for chunk in chunks:
        meta = chunk.metadata
        label = f"[Source: {meta.get('filename', 'unknown')}"
        if "page" in meta:
            label += f", page {meta['page']}"
        label += "]"
        context_blocks.append(f"{label}\n{chunk.page_content}")

        citations.append(
            {
                "document_id": meta.get("document_id"),
                "filename": meta.get("filename"),
                "page": meta.get("page"),
                "chunk_index": meta.get("chunk_index"),
                "snippet": chunk.page_content[:200],
            }
        )

    return context_blocks, citations