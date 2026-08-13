"""
Wraps a single persistent Chroma collection shared across all users and
documents. Isolation between users/documents is done via metadata filters
(user_id, document_id) rather than one Chroma collection per user — this
keeps things simple while the metadata filtering feature (a named
requirement) does double duty for both citations and access control.

Chroma metadata values must be str/int/float/bool (no None), so optional
fields like `page` are only included when present rather than set to null.
"""

import uuid
from functools import lru_cache

from langchain_chroma import Chroma
from langchain_core.documents import Document as LCDocument

from app.config.settings import settings
from app.services.rag.embeddings.embedder import get_embedding_function

COLLECTION_NAME = "documents"


@lru_cache
def _get_vector_store() -> Chroma:
    return Chroma(
        collection_name=COLLECTION_NAME,
        embedding_function=get_embedding_function(),
        persist_directory=settings.CHROMA_PERSIST_DIR,
    )


def add_chunks(
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    chunks: list[LCDocument],
) -> list[str]:
    """Embeds and stores chunks, tagging each with ownership + citation metadata."""
    store = _get_vector_store()

    texts = [chunk.page_content for chunk in chunks]
    metadatas = []
    for i, chunk in enumerate(chunks):
        metadata = {
            "document_id": str(document_id),
            "user_id": str(user_id),
            "filename": filename,
            "chunk_index": i,
        }
        # PyPDFLoader sets metadata["page"] (0-indexed); only include when present.
        if "page" in chunk.metadata:
            metadata["page"] = int(chunk.metadata["page"]) + 1  # display as 1-indexed
        metadatas.append(metadata)

    ids = [f"{document_id}_{i}" for i in range(len(chunks))]
    store.add_texts(texts=texts, metadatas=metadatas, ids=ids)
    return ids


def delete_by_document(document_id: uuid.UUID) -> None:
    store = _get_vector_store()
    # langchain_chroma's delete() only accepts explicit ids, not a `where`
    # filter — so we look up matching ids first via the underlying
    # collection, then delete by id.
    matches = store.get(where={"document_id": str(document_id)})
    ids = matches.get("ids", [])
    if ids:
        store.delete(ids=ids)


def similarity_search(
    query: str,
    user_id: uuid.UUID,
    document_ids: list[uuid.UUID] | None = None,
    k: int = 5,
) -> list[LCDocument]:
    """
    Retrieves the top-k most relevant chunks, always scoped to the
    requesting user_id so no query can ever surface another user's data.
    Optionally further scoped to a specific set of document_ids
    (multi-document RAG: search across only the docs the user selected).
    """
    store = _get_vector_store()

    if document_ids:
        where = {
            "$and": [
                {"user_id": str(user_id)},
                {"document_id": {"$in": [str(d) for d in document_ids]}},
            ]
        }
    else:
        where = {"user_id": str(user_id)}

    return store.similarity_search(query, k=k, filter=where)