"""
Hybrid retrieval: combines BM25 (keyword/lexical) with Chroma's vector
similarity search, merged by Reciprocal Rank Fusion (RRF).

Why hybrid at all: dense vector embeddings are good at semantic/paraphrase
matches but weak on exact tokens that rarely co-occur in training data —
part numbers, product codes, proper nouns, acronyms. BM25 is the opposite:
strong on exact term overlap, blind to synonyms/paraphrase. Fusing both
catches queries either one alone would miss.

Why RRF specifically (over normalizing + summing raw scores): BM25 scores
and cosine-similarity scores live on different, incomparable scales, and
naive min-max normalization is sensitive to outliers. RRF sidesteps that
entirely by fusing on *rank position* instead of raw score:

    rrf_score(doc) = sum over each ranking r that contains doc of 1 / (k + rank_in_r)

k (RRF_K, default 60) dampens the impact of very top ranks so one list
can't completely dominate the other. This is the same technique used by
Elasticsearch's and Azure AI Search's built-in hybrid search.
"""

import uuid

from langchain_core.documents import Document as LCDocument
from rank_bm25 import BM25Okapi

from app.config.settings import settings
from app.services.rag.vectorstore import chroma_store


def _chunk_key(doc: LCDocument) -> str:
    """Stable dedup/identity key: same one used when the chunk was written to Chroma."""
    meta = doc.metadata
    return f"{meta.get('document_id')}_{meta.get('chunk_index')}"


def _bm25_rank(query: str, corpus: list[LCDocument], k: int) -> list[LCDocument]:
    if not corpus:
        return []
    tokenized_corpus = [doc.page_content.lower().split() for doc in corpus]
    bm25 = BM25Okapi(tokenized_corpus)
    scores = bm25.get_scores(query.lower().split())
    ranked = sorted(zip(corpus, scores), key=lambda pair: pair[1], reverse=True)
    return [doc for doc, score in ranked[:k] if score > 0]


def hybrid_search(
    query: str,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID] | None = None,
    k: int | None = None,
) -> list[LCDocument]:
    """
    Returns up to `k` chunks (default settings.HYBRID_CANDIDATE_K), ranked
    by fused BM25 + vector rank. This is the *candidate* list — callers that
    also re-rank should ask for a larger k here and truncate after re-ranking.
    """
    candidate_k = k or settings.HYBRID_CANDIDATE_K

    vector_results = chroma_store.similarity_search_candidates(
        query, user_id=user_id, document_ids=document_ids, k=candidate_k
    )
    vector_ranked = [doc for doc, _score in vector_results]

    corpus = chroma_store.get_user_corpus(user_id, document_ids=document_ids)
    bm25_ranked = _bm25_rank(query, corpus, k=candidate_k)

    rrf_scores: dict[str, float] = {}
    doc_by_key: dict[str, LCDocument] = {}
    for ranked_list in (vector_ranked, bm25_ranked):
        for rank, doc in enumerate(ranked_list):
            key = _chunk_key(doc)
            doc_by_key[key] = doc
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (settings.RRF_K + rank + 1)

    fused_keys = sorted(rrf_scores, key=lambda key: rrf_scores[key], reverse=True)
    return [doc_by_key[key] for key in fused_keys[:candidate_k]]