from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.v1.auth import get_current_user
from app.core.cache import CacheClient, get_cache
from app.db.session import AsyncSessionLocal
from app.models.user import User
from app.schemas.user import UserSummary
from app.services.users import UserService

router = APIRouter()


@router.get("/me/summary", response_model=UserSummary)
async def my_summary(
    current_user: User = Depends(get_current_user),
    cache: CacheClient = Depends(get_cache),
) -> UserSummary:
    return await UserService(AsyncSessionLocal, cache).get_summary(current_user.id)

