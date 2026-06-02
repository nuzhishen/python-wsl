from __future__ import annotations

from datetime import timedelta

import jwt
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenPair, UserCreate


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def register(self, payload: UserCreate) -> User:
        existing = await self._get_user_by_email(payload.email)
        if existing:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

        user = User(email=payload.email.lower(), hashed_password=hash_password(payload.password))
        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def login(self, payload: LoginRequest) -> TokenPair:
        user = await self._get_user_by_email(payload.email)
        if not user or not verify_password(payload.password, user.hashed_password):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is inactive")
        token_pair = await self._issue_token_pair(user)
        await self.session.commit()
        return token_pair

    async def refresh(self, refresh_token: str) -> TokenPair:
        stored_token = await self._get_valid_refresh_token(refresh_token)
        if stored_token is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

        user = await self.session.get(User, stored_token.user_id)
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

        stored_token.revoked_at = utc_now()
        token_pair = await self._issue_token_pair(user)
        await self.session.commit()
        return token_pair

    async def logout(self, refresh_token: str) -> bool:
        stored_token = await self._get_valid_refresh_token(refresh_token)
        if stored_token is None:
            return False

        stored_token.revoked_at = utc_now()
        await self.session.commit()
        return True

    async def authenticate_access_token(self, token: str) -> User:
        try:
            payload = decode_access_token(token)
        except jwt.PyJWTError as exc:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token") from exc

        if payload.get("type") != "access" or not payload.get("sub"):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")

        user = await self.session.get(User, payload["sub"])
        if not user or not user.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")
        return user

    async def _issue_token_pair(self, user: User) -> TokenPair:
        refresh_token = create_refresh_token()
        settings = get_settings()
        stored_token = RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_token),
            expires_at=utc_now() + timedelta(days=settings.refresh_token_expire_days),
        )
        self.session.add(stored_token)
        await self.session.flush()
        return TokenPair(access_token=create_access_token(user.id), refresh_token=refresh_token)

    async def _get_user_by_email(self, email: str) -> User | None:
        result = await self.session.execute(select(User).where(User.email == email.lower()))
        return result.scalar_one_or_none()

    async def _get_valid_refresh_token(self, token: str) -> RefreshToken | None:
        result = await self.session.execute(
            select(RefreshToken)
            .where(RefreshToken.token_hash == hash_token(token))
            .where(RefreshToken.revoked_at.is_(None))
            .where(RefreshToken.expires_at > utc_now())
        )
        return result.scalar_one_or_none()
