"""
Cross-encoder re-ranking.

Why this exists on top of retrieval that already returns "relevant"
results: a bi-encoder (the embedding model used for the vector store)
scores the query and each chunk *independently*, then compares vectors —
cheap, so it scales to searching millions of chunks, but it can only
capture coarse similarity. A cross-encoder instead feeds the (query, chunk)
pair into the model *together*, so it can attend to how the two actually
relate to each other — which is a materially better relevance signal, at
the cost of being too slow to run over the whole corpus. So the standard
pattern (used here) is: cheap retrieval gets a wide candidate net (top-20
via hybrid search), then the expensive-but-accurate cross-encoder re-scores
just those candidates and we keep the true top-K for the prompt. This is
also the answer to "why not just increase K on vector search" — more
candidates without re-ranking just means more noise reaching the LLM; the
cross-encoder step is what actually improves precision at the top.
"""

from functools import lru_cache

from langchain_core.documents import Document as LCDocument
from sentence_transformers import CrossEncoder

from app.config.settings import settings


@lru_cache
def _get_cross_encoder() -> CrossEncoder:
    # Loaded lazily and cached: importing/loading the model has real cost,
    # so we only pay it once per process and only if re-ranking is ever used.
    return CrossEncoder(settings.RERANK_MODEL_NAME)


def rerank(query: str, candidates: list[LCDocument], top_k: int) -> list[LCDocument]:
    """Re-scores `candidates` against `query` with a cross-encoder and returns the top_k."""
    if not candidates:
        return []

    model = _get_cross_encoder()
    pairs = [(query, doc.page_content) for doc in candidates]
    scores = model.predict(pairs)

    ranked = sorted(zip(candidates, scores), key=lambda pair: pair[1], reverse=True)
    return [doc for doc, _score in ranked[:top_k]]