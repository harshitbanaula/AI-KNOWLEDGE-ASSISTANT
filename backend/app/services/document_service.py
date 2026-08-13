"""
Business logic for document management. Handles the full upload flow:
validate -> generate a safe on-disk name -> write to disk -> persist
the DB record -> run the RAG ingestion pipeline (load/split/embed/store).
Also owns delete (DB row + file on disk + vector store entries together,
so none of the three ever drift out of sync).
"""

import logging
import os
import uuid

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import settings
from app.core.exceptions import NotFoundException
from app.models.document import Document, DocumentStatus
from app.repositories.document_repository import DocumentRepository
from app.services.rag import ingestion_service
from app.services.rag.vectorstore import chroma_store
from app.utils.file_validation import validate_file

logger = logging.getLogger(__name__)


class DocumentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.doc_repo = DocumentRepository(db)

    async def upload(self, user_id: uuid.UUID, file: UploadFile) -> Document:
        contents = await file.read()
        extension = validate_file(file.content_type, len(contents))

        os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

        stored_filename = f"{uuid.uuid4().hex}{extension}"
        file_path = os.path.join(settings.UPLOAD_DIR, stored_filename)

        with open(file_path, "wb") as f:
            f.write(contents)

        document = await self.doc_repo.create(
            user_id=user_id,
            original_filename=file.filename or "unnamed",
            stored_filename=stored_filename,
            file_path=file_path,
            content_type=file.content_type,
            file_size_bytes=len(contents),
        )

        await self.doc_repo.update_status(document, DocumentStatus.PROCESSING)
        try:
            chunk_count = ingestion_service.ingest_document(
                document_id=document.id,
                user_id=user_id,
                filename=document.original_filename,
                file_path=file_path,
                content_type=file.content_type,
            )
            document = await self.doc_repo.update_status(
                document, DocumentStatus.INDEXED, chunk_count=chunk_count
            )
        except Exception:
            logger.exception("Ingestion failed for document %s", document.id)
            document = await self.doc_repo.update_status(document, DocumentStatus.FAILED)

        return document

    async def get(self, document_id: uuid.UUID, user_id: uuid.UUID) -> Document:
        document = await self.doc_repo.get_by_id(document_id, user_id)
        if document is None:
            raise NotFoundException("Document not found")
        return document

    async def list_documents(
        self, user_id: uuid.UUID, limit: int = 50, offset: int = 0
    ) -> tuple[list[Document], int]:
        return await self.doc_repo.list_by_user(user_id, limit, offset)

    async def delete(self, document_id: uuid.UUID, user_id: uuid.UUID) -> None:
        document = await self.get(document_id, user_id)
        if os.path.exists(document.file_path):
            os.remove(document.file_path)
        chroma_store.delete_by_document(document.id)
        await self.doc_repo.delete(document)