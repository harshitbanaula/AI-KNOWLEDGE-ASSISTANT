"""
Orchestrates the indexing pipeline for one document:
load -> split -> embed & store in Chroma.
Called right after a successful upload (see DocumentService.upload).
Returns the chunk count so the caller can persist it on the Document row.
"""

import logging
import uuid

from app.services.rag.document_loaders.loader import load_document
from app.services.rag.text_splitters.splitter import split_documents
from app.services.rag.vectorstore import chroma_store

logger = logging.getLogger(__name__)


def ingest_document(
    document_id: uuid.UUID,
    user_id: uuid.UUID,
    filename: str,
    file_path: str,
    content_type: str,
) -> int:
    """
    Runs the full ingestion pipeline. Raises on failure — the caller
    (DocumentService) is responsible for catching this and marking the
    document's status as FAILED rather than leaving it stuck as UPLOADED.
    """
    raw_documents = load_document(file_path, content_type)
    if not raw_documents or not any(doc.page_content.strip() for doc in raw_documents):
        raise ValueError("No extractable text found in document")

    chunks = split_documents(raw_documents)
    if not chunks:
        raise ValueError("Document produced zero chunks after splitting")

    chroma_store.add_chunks(document_id, user_id, filename, chunks)

    logger.info("Indexed document %s into %d chunks", document_id, len(chunks))
    return len(chunks)