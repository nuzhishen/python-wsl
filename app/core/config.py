from __future__ import annotations

from functools import lru_cache

from pydantic import AnyUrl, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    project_name: str = "python-wsl"
    version: str = "0.1.0"
    app_env: str = "local"
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/python_wsl"
    redis_url: AnyUrl = "redis://localhost:6379/0"
    jwt_secret_key: str = Field(default="change-this-secret-in-production", min_length=16)
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=15, ge=1)
    refresh_token_expire_days: int = Field(default=7, ge=1)
    user_cache_ttl_seconds: int = Field(default=300, ge=1)
    password_hash_iterations: int = Field(default=390_000, ge=1)

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
