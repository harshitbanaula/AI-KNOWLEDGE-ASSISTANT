"""
Business logic for authentication. The API layer (app/api/v1/auth.py) calls
this — it never talks to the repository or DB session directly.
"""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BadRequestException, ConflictException, UnauthorizedException
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models.user import User
from app.repositories import token_repository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import Token, UserCreate


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)

    async def register(self, data: UserCreate) -> User:
        existing = await self.user_repo.get_by_email(data.email)
        if existing:
            raise ConflictException("A user with this email already exists")

        hashed = hash_password(data.password)
        return await self.user_repo.create(
            email=data.email, hashed_password=hashed, full_name=data.full_name
        )

    async def authenticate(self, email: str, password: str) -> User:
        user = await self.user_repo.get_by_email(email)
        if not user or not verify_password(password, user.hashed_password):
            raise UnauthorizedException("Incorrect email or password")
        if not user.is_active:
            raise BadRequestException("This account has been deactivated")
        return user

    async def issue_tokens(self, user: User) -> Token:
        subject = str(user.id)
        access = create_access_token(subject)
        refresh, jti = create_refresh_token(subject)
        await token_repository.store_refresh_session(user.id, jti)
        return Token(access_token=access, refresh_token=refresh)

    async def refresh_access_token(self, refresh_token: str) -> Token:
        payload = decode_token(refresh_token)
        if payload is None or payload.get("type") != "refresh":
            raise UnauthorizedException("Invalid or expired refresh token")

        user_id, jti = payload.get("sub"), payload.get("jti")
        if not user_id or not jti:
            raise UnauthorizedException("Invalid refresh token payload")
        if not await token_repository.is_refresh_session_valid(uuid.UUID(user_id), jti):
            raise UnauthorizedException("Refresh token has been revoked or expired")

        await token_repository.revoke_refresh_session(uuid.UUID(user_id), jti)
        user = await self.user_repo.get_by_id(uuid.UUID(user_id))
        if user is None or not user.is_active:
            raise UnauthorizedException("User no longer exists or is inactive")
        return await self.issue_tokens(user)

    async def logout(self, refresh_token: str) -> None:
        payload = decode_token(refresh_token)
        if payload and payload.get("type") == "refresh":
            user_id, jti = payload.get("sub"), payload.get("jti")
            if user_id and jti:
                await token_repository.revoke_refresh_session(uuid.UUID(user_id), jti)