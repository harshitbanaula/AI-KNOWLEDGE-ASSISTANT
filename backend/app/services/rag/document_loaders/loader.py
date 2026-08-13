"""
Loads raw text out of an uploaded file, returning LangChain Document
objects (page_content + metadata). Keeping page numbers in metadata here
is what lets the chat endpoint cite "page 4" later — if we flattened
everything to one big string now, that information would be gone for good.

One function per file type, dispatched by content_type. Adding a new type
(HTML, JSON, XML per the roadmap) means adding one function + one dict entry.
"""

import csv

from langchain_community.document_loaders import Docx2txtLoader, PyPDFLoader
from langchain_core.documents import Document as LCDocument

from app.core.exceptions import BadRequestException


def _load_pdf(file_path: str) -> list[LCDocument]:
    # PyPDFLoader gives one LCDocument per page, with metadata["page"] set —
    # exactly what we need for page-level citations later.
    return PyPDFLoader(file_path).load()


def _load_docx(file_path: str) -> list[LCDocument]:
    return Docx2txtLoader(file_path).load()


def _load_text(file_path: str) -> list[LCDocument]:
    with open(file_path, encoding="utf-8") as f:
        content = f.read()
    return [LCDocument(page_content=content, metadata={})]


def _load_csv(file_path: str) -> list[LCDocument]:
    # One LCDocument per row, columns joined as "col: value" pairs — keeps
    # each row's fields together and readable to the LLM at query time.
    documents = []
    with open(file_path, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            content = "\n".join(f"{k}: {v}" for k, v in row.items())
            documents.append(LCDocument(page_content=content, metadata={"row": i}))
    return documents


_LOADERS = {
    "application/pdf": _load_pdf,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": _load_docx,
    "text/plain": _load_text,
    "text/markdown": _load_text,
    "text/csv": _load_csv,
}


def load_document(file_path: str, content_type: str) -> list[LCDocument]:
    loader_fn = _LOADERS.get(content_type)
    if loader_fn is None:
        raise BadRequestException(f"No loader available for content type '{content_type}'")
    return loader_fn(file_path)