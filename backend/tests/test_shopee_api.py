import hashlib
import hmac
from urllib.parse import parse_qs, urlparse

from app.api import shopee as sp
from app.connectors.shopee import sign


def test_push_signature():
    key, url, body = "k", "https://smilenutsdata.com/api/shopee/push", b'{"code":0}'
    good = hmac.new(key.encode(), url.encode() + b"|" + body, hashlib.sha256).hexdigest()
    assert sp.push_signature_ok(key, url, body, good)
    assert not sp.push_signature_ok(key, url, body, "bad")
    assert not sp.push_signature_ok("", url, body, good)


def test_auth_url_signed(monkeypatch):
    monkeypatch.setattr(sp.settings, "shopee_partner_id", 123)
    monkeypatch.setattr(sp.settings, "shopee_partner_key", "secret")
    u = urlparse(sp.auth_url("https://smilenutsdata.com/oauth/shopee/callback"))
    q = {k: v[0] for k, v in parse_qs(u.query).items()}
    assert u.path == sp.AUTH_PATH and q["redirect"].endswith("/oauth/shopee/callback")
    assert q["sign"] == sign("secret", 123, sp.AUTH_PATH, int(q["timestamp"]))


def test_get_unwraps_response_or_top_level():
    import asyncio

    import httpx

    from app.connectors.shopee import ShopeeConnector

    bodies = {"/wrapped": {"error": "", "response": {"order_list": []}},
              "/flat": {"error": "", "shop_name": "Oh Smile", "region": "VN"}}
    c = ShopeeConnector(access_token="t")
    c.client = httpx.AsyncClient(base_url="https://x",
                                 transport=httpx.MockTransport(lambda r: httpx.Response(200, json=bodies[r.url.path])))
    assert asyncio.run(c._get("/wrapped", {})) == {"order_list": []}
    assert asyncio.run(c._get("/flat", {}))["shop_name"] == "Oh Smile"


def test_refresh_error_is_explicit():
    import asyncio

    import httpx
    import pytest

    from app.connectors.shopee import ShopeeConnector

    c = ShopeeConnector(access_token="t")
    c.client = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json={"error": "error_auth", "message": "Invalid refresh_token"})))
    with pytest.raises(RuntimeError, match="uỷ quyền lại"):
        asyncio.run(c.refresh("bad"))
