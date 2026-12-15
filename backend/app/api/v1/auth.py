"""
POST /auth/register
POST /auth/login
POST /auth/refresh
POST /auth/logout
GET  /auth/me
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.deps import get_current_user
from app.database.session import get_db
from app.middleware.rate_limit import RateLimiter
from app.models.user import User
from app.schemas.auth import RefreshRequest, Token, UserCreate, UserLogin, UserRead
from app.services.auth.auth_service import AuthService

router = APIRouter()


@router.post(
    "/register",
    response_model=UserRead,
    status_code=201,
    dependencies=[Depends(RateLimiter(times=10, seconds=60))],
)
async def register(data: UserCreate, db: AsyncSession = Depends(get_db)) -> User:
    service = AuthService(db)
    return await service.register(data)


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(RateLimiter(times=5, seconds=60))],
)
async def login(data: UserLogin, db: AsyncSession = Depends(get_db)) -> Token:
    service = AuthService(db)
    user = await service.authenticate(data.email, data.password)
    return await service.issue_tokens(user)


@router.post(
    "/refresh",
    response_model=Token,
    dependencies=[Depends(RateLimiter(times=10, seconds=60))],
)
async def refresh(data: RefreshRequest, db: AsyncSession = Depends(get_db)) -> Token:
    service = AuthService(db)
    return await service.refresh_access_token(data.refresh_token)


@router.post("/logout", status_code=204)
async def logout(data: RefreshRequest, db: AsyncSession = Depends(get_db)) -> None:
    service = AuthService(db)
    await service.logout(data.refresh_token)


@router.get("/me", response_model=UserRead)
async def get_me(current_user: User = Depends(get_current_user)) -> User:
    return current_user