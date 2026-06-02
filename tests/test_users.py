from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.cache import CacheClient
from app.core.security import hash_password, hash_token, utc_now
from app.db.base import Base
from app.models import RefreshToken, User
from app.services.users import UserService


class FakeRedis:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.deleted_keys: list[str] = []
        self.closed = False

    async def get(self, key: str) -> str | None:
        return self.values.get(key)

    async def set(self, key: str, value: str, ex: int) -> None:
        self.values[key] = value

    async def delete(self, key: str) -> None:
        self.deleted_keys.append(key)
        self.values.pop(key, None)

    async def aclose(self) -> None:
        self.closed = True


@pytest.fixture
async def session_factory() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", connect_args={"check_same_thread": False})
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    yield factory
    await engine.dispose()


async def create_user(factory: async_sessionmaker[AsyncSession]) -> User:
    async with factory() as session:
        user = User(email="cached@example.com", hashed_password=hash_password("strong-password"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


@pytest.mark.asyncio
async def test_cache_client_reads_writes_and_deletes_json() -> None:
    redis = FakeRedis()
    cache = CacheClient(redis)  # type: ignore[arg-type]

    assert await cache.get_json("missing") is None

    await cache.set_json("user:1", {"id": "1", "active": True}, ttl_seconds=60)
    assert await cache.get_json("user:1") == {"id": "1", "active": True}

    await cache.delete("user:1")
    assert redis.deleted_keys == ["user:1"]
    assert await cache.get_json("user:1") is None


@pytest.mark.asyncio
async def test_user_service_caches_profile_and_counts_tokens(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user = await create_user(session_factory)
    cache = CacheClient(FakeRedis())  # type: ignore[arg-type]

    async with session_factory() as session:
        session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token("active-token"),
                expires_at=utc_now() + timedelta(days=1),
            )
        )
        session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token("expired-token"),
                expires_at=utc_now() - timedelta(days=1),
            )
        )
        await session.commit()

    service = UserService(session_factory, cache)
    first_summary = await service.get_summary(user.id)
    second_summary = await service.get_summary(user.id)

    assert first_summary.profile.email == user.email
    assert first_summary.active_refresh_tokens == 1
    assert first_summary.cached is False
    assert second_summary.cached is True

    await service.invalidate_profile(user.id)
    assert await cache.get_json(f"users:profile:{user.id}") is None


@pytest.mark.asyncio
async def test_user_service_raises_for_missing_user(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    service = UserService(session_factory, CacheClient(FakeRedis()))  # type: ignore[arg-type]

    with pytest.raises(HTTPException) as exc_info:
        await service.get_cached_profile("missing-user")

    assert exc_info.value.status_code == 404
