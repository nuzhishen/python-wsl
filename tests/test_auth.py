from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.security import verify_password

REGISTER_PAYLOAD = {"email": "user@example.com", "password": "strong-password"}


@pytest.mark.asyncio
async def test_register_login_me_refresh_and_logout(client: AsyncClient) -> None:
    register_response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert register_response.status_code == 201
    registered_user = register_response.json()
    assert registered_user["email"] == REGISTER_PAYLOAD["email"]
    assert registered_user["is_active"] is True
    assert "hashed_password" not in registered_user

    login_response = await client.post("/api/v1/auth/login", json=REGISTER_PAYLOAD)
    assert login_response.status_code == 200
    tokens = login_response.json()
    assert tokens["token_type"] == "bearer"

    me_response = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_response.status_code == 200
    assert me_response.json()["id"] == registered_user["id"]

    refresh_response = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refresh_response.status_code == 200
    rotated_tokens = refresh_response.json()
    assert rotated_tokens["refresh_token"] != tokens["refresh_token"]

    reused_refresh_response = await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert reused_refresh_response.status_code == 401

    logout_response = await client.post("/api/v1/auth/logout", json={"refresh_token": rotated_tokens["refresh_token"]})
    assert logout_response.status_code == 204

    post_logout_refresh_response = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated_tokens["refresh_token"]},
    )
    assert post_logout_refresh_response.status_code == 401


@pytest.mark.asyncio
async def test_register_rejects_duplicate_email(client: AsyncClient) -> None:
    first_response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert first_response.status_code == 201

    duplicate_response = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert duplicate_response.status_code == 409


@pytest.mark.asyncio
async def test_login_rejects_invalid_password(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)

    response = await client.post(
        "/api/v1/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": "wrong-password"},
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_me_rejects_bad_token(client: AsyncClient) -> None:
    response = await client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_logout_rejects_unknown_refresh_token(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/logout", json={"refresh_token": "unknown-refresh-token-value-000000"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_validation_errors(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/register", json={"email": "bad-email", "password": "short"})
    assert response.status_code == 422


def test_verify_password_rejects_malformed_hashes() -> None:
    assert verify_password("strong-password", "not-a-valid-hash") is False
    assert verify_password("strong-password", "sha256$1$salt$digest") is False
