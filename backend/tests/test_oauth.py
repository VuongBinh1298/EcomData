"""TikTok OAuth exchange: TikTok errors must surface as readable 400s, not 500s."""
import asyncio

import pytest
from fastapi import HTTPException

from app.api import oauth
from app.config import settings
from app.connectors.tiktok import TikTokConnector


class _FakeResponse:
    def __init__(self, body):
        self._body = body

    def json(self):
        return self._body


class _FakeClient:
    def __init__(self, *a, **kw):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def aclose(self):  # TikTokConnector also builds its client from this class
        return None

    async def get(self, url, params=None):
        return _FakeResponse({"code": 0, "message": "success", "data": {
            "access_token": "at", "refresh_token": "rt", "access_token_expire_in": 0, "seller_name": "x"}})


@pytest.fixture
def token_ok(monkeypatch):
    monkeypatch.setattr(settings, "tiktok_app_key", "k")
    monkeypatch.setattr(settings, "tiktok_app_secret", "s")
    monkeypatch.setattr(oauth.httpx, "AsyncClient", _FakeClient)


def _shops_refused(message):
    async def fake_call(self, method, path, query=None, body=None):
        raise RuntimeError(f"TikTok {path}: {message}")
    return fake_call


def test_shop_lookup_scope_error_becomes_400(monkeypatch, token_ok):
    monkeypatch.setattr(TikTokConnector, "_call", _shops_refused(
        "105005 Access denied. This app has not been granted any access scope"))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oauth.exchange_code("CODE"))
    assert exc.value.status_code == 400
    assert "scope" in exc.value.detail and "ủy quyền lại" in exc.value.detail


def test_shop_lookup_other_error_keeps_tiktok_message(monkeypatch, token_ok):
    monkeypatch.setattr(TikTokConnector, "_call", _shops_refused("99999 boom"))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(oauth.exchange_code("CODE"))
    assert exc.value.status_code == 400
    assert "99999 boom" in exc.value.detail


def test_callback_shows_readable_error_page(monkeypatch, token_ok):
    monkeypatch.setattr(TikTokConnector, "_call", _shops_refused("105005 Access denied"))
    page = asyncio.run(oauth.callback(code="CODE"))
    assert "❌" in page and "scope" in page
