"""Shared owner-login helpers for authenticated API tests."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient, Response

from mtip.config import get_settings


async def owner_headers(client: AsyncClient) -> dict[str, str]:
    settings = get_settings()
    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": settings.bootstrap_owner_email,
            "password": settings.bootstrap_owner_password.get_secret_value(),
        },
    )
    assert login.status_code == 200, login.text
    payload = login.json()
    assert payload.get("access_token"), payload
    # Login also sets an HttpOnly session cookie. Tests that call the raw client
    # without Authorization are asserting the anonymous path, so drop that cookie.
    client.cookies.clear()
    return {"Authorization": f"Bearer {payload['access_token']}"}


class AuthedClient:
    """AsyncClient wrapper that attaches the owner session unless overridden."""

    def __init__(self, client: AsyncClient, headers: dict[str, str]) -> None:
        self._client = client
        self._headers = headers

    def _merge(self, headers: dict[str, str] | None) -> dict[str, str]:
        merged = dict(self._headers)
        if headers:
            merged.update(headers)
        return merged

    async def get(self, url: str, **kwargs: Any) -> Response:
        kwargs["headers"] = self._merge(kwargs.get("headers"))
        return await self._client.get(url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> Response:
        kwargs["headers"] = self._merge(kwargs.get("headers"))
        return await self._client.post(url, **kwargs)

    async def put(self, url: str, **kwargs: Any) -> Response:
        kwargs["headers"] = self._merge(kwargs.get("headers"))
        return await self._client.put(url, **kwargs)

    async def patch(self, url: str, **kwargs: Any) -> Response:
        kwargs["headers"] = self._merge(kwargs.get("headers"))
        return await self._client.patch(url, **kwargs)

    async def delete(self, url: str, **kwargs: Any) -> Response:
        kwargs["headers"] = self._merge(kwargs.get("headers"))
        return await self._client.delete(url, **kwargs)
