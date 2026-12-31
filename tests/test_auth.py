"""Auth helper tests."""
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app.auth import get_api_key_or_user


def _request() -> Request:
    return Request({"type": "http", "method": "GET", "path": "/", "headers": []})


@pytest.mark.asyncio
async def test_get_api_key_or_user_rejects_when_api_key_auth_disabled():
    with patch("app.auth.settings.ENABLE_API_KEY_AUTH", False), patch(
        "app.auth.settings.API_KEYS", ["unused"]
    ):
        with pytest.raises(HTTPException) as exc:
            await get_api_key_or_user(
                request=_request(),
                api_key=None,
                credentials=None,
                db=None,
            )
    assert exc.value.status_code == 401


@pytest.mark.asyncio
async def test_get_api_key_or_user_accepts_valid_api_key():
    with patch("app.auth.settings.ENABLE_API_KEY_AUTH", True), patch(
        "app.auth.settings.API_KEYS", ["test-key"]
    ):
        allowed = await get_api_key_or_user(
            request=_request(),
            api_key="test-key",
            credentials=None,
            db=None,
        )
    assert allowed is True
