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


def test_settlements_split_into_short_windows():
    import asyncio
    from datetime import datetime, timedelta, timezone

    import httpx

    from app.connectors.shopee import WALLET_WINDOW, ShopeeConnector

    seen = []

    def handler(r):
        q = r.url.params
        seen.append((int(q["create_time_from"]), int(q["create_time_to"])))
        return httpx.Response(200, json={"error": "", "response": {"transaction_list": [
            {"order_sn": f"SN{len(seen)}", "amount": 10, "create_time": q["create_time_from"]}], "more": False}})

    c = ShopeeConnector(access_token="t")
    c.client = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(handler))
    until = datetime(2026, 12, 16, tzinfo=timezone.utc)
    out = asyncio.run(c.fetch_settlements(until - timedelta(days=180), until))
    assert len(seen) == 13 and len(out) == 13
    assert all(b - a <= WALLET_WINDOW.total_seconds() for a, b in seen)
    assert seen[0][0] == int((until - timedelta(days=180)).timestamp()) and seen[-1][1] == int(until.timestamp())


def test_ads_split_into_month_windows():
    import asyncio
    from datetime import date, datetime

    import httpx

    from app.connectors.shopee import ADS_WINDOW_DAYS, ShopeeConnector

    seen = []

    def handler(r):
        a = datetime.strptime(r.url.params["start_date"], "%d-%m-%Y").date()
        b = datetime.strptime(r.url.params["end_date"], "%d-%m-%Y").date()
        seen.append((a, b))
        return httpx.Response(200, json={"error": "", "response": [{"date": r.url.params["start_date"], "expense": 1}]})

    c = ShopeeConnector(access_token="t")
    c.client = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(handler))
    out = asyncio.run(c.fetch_ads(date(2026, 8, 18), date(2026, 12, 16)))
    assert seen[0][0] == date(2026, 8, 18) and seen[-1][1] == date(2026, 12, 16)
    assert all((b - a).days < ADS_WINDOW_DAYS for a, b in seen)
    assert all((n[0] - p[1]).days == 1 for p, n in zip(seen, seen[1:]))  # liền mạch, không trùng ngày
    assert len(out) == len(seen)
