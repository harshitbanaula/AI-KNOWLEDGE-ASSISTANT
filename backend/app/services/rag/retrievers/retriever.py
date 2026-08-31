"""
Sits between ChatService and retrieval: turns retrieved chunks into
(a) formatted context blocks the LLM can read with clear source labels,
and (b) a structured citations list the API returns to the frontend so
it can show "Source: filename, page 3" next to the answer.

Retrieval itself is a three-stage pipeline, each stage independently
toggleable via settings so the effect of hybrid search / re-ranking can
be demonstrated/A-B'd on or off:

    1. Candidate generation — hybrid_search() (BM25 + vector, RRF-fused)
       if HYBRID_SEARCH_ENABLED, else plain chroma_store.similarity_search().
    2. Re-ranking — reranker.rerank() cross-encoder scoring, if
       RERANK_ENABLED, narrowing the candidate pool to the final top-K.
    3. Formatting — this module, unchanged regardless of which stages ran.
"""

import uuid

from app.config.settings import settings
from app.services.rag.retrievers.hybrid import hybrid_search
from app.services.rag.retrievers.reranker import rerank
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
    top_k = k or settings.DEFAULT_TOP_K

    if settings.HYBRID_SEARCH_ENABLED:
        candidates = hybrid_search(query, user_id=user_id, document_ids=document_ids)
    else:
        candidates = chroma_store.similarity_search(
            query, user_id=user_id, document_ids=document_ids, k=top_k
        )

    if settings.RERANK_ENABLED:
        chunks = rerank(query, candidates, top_k=top_k)
    else:
        chunks = candidates[:top_k]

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