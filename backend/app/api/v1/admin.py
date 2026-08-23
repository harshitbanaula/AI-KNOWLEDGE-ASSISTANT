"""GET /admin/stats — platform-wide counts for a lightweight ops view."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_admin
from app.database.session import get_db
from app.models.chat import Message
from app.models.document import Document
from app.models.user import User

router = APIRouter()


@router.get("/stats")
async def get_platform_stats(
    _: User = Depends(get_current_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    total_users = await db.scalar(select(func.count(User.id)))
    total_documents = await db.scalar(select(func.count(Document.id)))
    total_messages = await db.scalar(select(func.count(Message.id)))

    status_rows = await db.execute(
        select(Document.status, func.count(Document.id)).group_by(Document.status)
    )
    documents_by_status = {status.value: count for status, count in status_rows.all()}

    return {
        "total_users": total_users,
        "total_documents": total_documents,
        "total_messages": total_messages,
        "documents_by_status": documents_by_status,
    }