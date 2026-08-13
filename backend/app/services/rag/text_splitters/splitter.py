"""
Splits loaded documents into retrieval-sized chunks. Chunk size and
overlap are configurable (per RAG feature requirements) with sensible
defaults from settings — callers can override per-request later if the
API ever exposes that as a document-level setting.
"""

from langchain_core.documents import Document as LCDocument
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config.settings import settings


def split_documents(
    documents: list[LCDocument],
    chunk_size: int | None = None,
    chunk_overlap: int | None = None,
) -> list[LCDocument]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size or settings.DEFAULT_CHUNK_SIZE,
        chunk_overlap=chunk_overlap or settings.DEFAULT_CHUNK_OVERLAP,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    return splitter.split_documents(documents)