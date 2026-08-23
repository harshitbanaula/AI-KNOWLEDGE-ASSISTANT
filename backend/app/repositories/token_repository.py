"""
Refresh-token session store in Redis. A bare JWT refresh token can't be
revoked before it expires — no real logout, no way to kill a stolen
token. This makes each issued refresh token a Redis key with a TTL
matching its own expiry, so "is this session still valid" and "kill
this session" become simple key operations instead of a DB table.
"""

import uuid
from datetime import timedelta

from app.config.settings import settings
from app.core.redis_client import redis_client


def _key(user_id: uuid.UUID, jti: str) -> str:
    return f"refresh_session:{user_id}:{jti}"


async def store_refresh_session(user_id: uuid.UUID, jti: str) -> None:
    await redis_client.set(
        _key(user_id, jti),
        "valid",
        ex=timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )


async def is_refresh_session_valid(user_id: uuid.UUID, jti: str) -> bool:
    return await redis_client.exists(_key(user_id, jti)) == 1


async def revoke_refresh_session(user_id: uuid.UUID, jti: str) -> None:
    await redis_client.delete(_key(user_id, jti))


async def revoke_all_sessions(user_id: uuid.UUID) -> None:
    """Logout-everywhere — call on password change or 'sign out all devices'."""
    keys = [k async for k in redis_client.scan_iter(match=f"refresh_session:{user_id}:*")]
    if keys:
        await redis_client.delete(*keys)