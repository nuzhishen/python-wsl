from __future__ import annotations

import asyncio
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.cache import CacheClient
from app.core.config import get_settings
from app.core.security import utc_now
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.user import UserProfile, UserSummary


class UserService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession], cache: CacheClient) -> None:
        self.session_factory = session_factory
        self.cache = cache
        self.settings = get_settings()

    async def get_summary(self, user_id: str) -> UserSummary:
        profile_result, active_token_count = await asyncio.gather(
            self.get_cached_profile(user_id),
            self.count_active_refresh_tokens(user_id),
        )
        profile, cached = profile_result
        return UserSummary(profile=profile, active_refresh_tokens=active_token_count, cached=cached)

    async def get_cached_profile(self, user_id: str) -> tuple[UserProfile, bool]:
        cache_key = self._profile_cache_key(user_id)
        cached_profile = await self.cache.get_json(cache_key)
        if cached_profile is not None:
            return UserProfile.model_validate(cached_profile), True

        async with self.session_factory() as session:
            user = await session.get(User, user_id)
            if user is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

            profile = UserProfile.model_validate(user)
            await self.cache.set_json(cache_key, profile.model_dump(mode="json"), self.settings.user_cache_ttl_seconds)
            return profile, False

    async def count_active_refresh_tokens(self, user_id: str) -> int:
        async with self.session_factory() as session:
            result = await session.execute(
                select(func.count(RefreshToken.id)).where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                    RefreshToken.expires_at > utc_now(),
                )
            )
            return int(result.scalar_one())

    async def invalidate_profile(self, user_id: str) -> None:
        await self.cache.delete(self._profile_cache_key(user_id))

    @staticmethod
    def _profile_cache_key(user_id: str) -> str:
        return f"users:profile:{user_id}"

