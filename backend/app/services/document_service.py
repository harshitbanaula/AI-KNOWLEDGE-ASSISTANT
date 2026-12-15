"""
Business logic for document management. Upload now validates, stores
the file, and creates the DB row — then returns immediately. The RAG
ingestion pipeline (load/split/embed/store) runs afterward as a
background task so the HTTP response isn't blocked on embedding a
possibly-large file. Also owns delete (DB row + file on disk + vector
store entries together, so none of the three ever drift out of sync).
"""

import logging
import os
import uuid

from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.config.settings import settings
from app.core.exceptions import NotFoundException
from app.database.session import AsyncSessionLocal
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
        # Ingestion is no longer run here — status stays UPLOADED and the
        # caller (the route) schedules run_ingestion_task as a background task.
        return document

    @staticmethod
    async def run_ingestion_task(
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        filename: str,
        file_path: str,
        content_type: str,
    ) -> None:
        """
        Runs after the HTTP response has already been sent. Cannot reuse
        the request's AsyncSession — get_db's `finally` already closed it
        by the time this runs — so it opens its own from the shared
        sessionmaker.
        """
        async with AsyncSessionLocal() as db:
            doc_repo = DocumentRepository(db)
            document = await doc_repo.get_by_id(document_id, user_id)
            if document is None:
                logger.warning("Document %s vanished before indexing ran", document_id)
                return

            await doc_repo.update_status(document, DocumentStatus.PROCESSING)
            try:
                chunk_count = ingestion_service.ingest_document(
                    document_id=document_id,
                    user_id=user_id,
                    filename=filename,
                    file_path=file_path,
                    content_type=content_type,
                )
                await doc_repo.update_status(
                    document, DocumentStatus.INDEXED, chunk_count=chunk_count
                )
            except Exception:
                logger.exception("Ingestion failed for document %s", document_id)
                await doc_repo.update_status(document, DocumentStatus.FAILED)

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