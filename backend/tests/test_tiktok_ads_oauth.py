from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException

from app.api import tiktok_ads_oauth as ta


def test_auth_url_and_state(monkeypatch):
    monkeypatch.setattr(ta.settings, "tiktok_ads_app_id", "app1")
    monkeypatch.setattr(ta.settings, "tiktok_ads_app_secret", "s")
    st = ta._new_state()
    q = {k: v[0] for k, v in parse_qs(urlparse(ta.auth_url("https://x.com/oauth/tiktok-ads/callback", st)).query).items()}
    assert q == {"app_id": "app1", "state": st, "redirect_uri": "https://x.com/oauth/tiktok-ads/callback"}
    ta._check_state(st)
    with pytest.raises(HTTPException):
        ta._check_state(st)  # dùng 1 lần


def test_requires_keys(monkeypatch):
    monkeypatch.setattr(ta.settings, "tiktok_ads_app_id", "")
    with pytest.raises(HTTPException):
        ta.auth_url("https://x", "s")


def test_pick_advertiser_and_store():
    assert ta.pick_advertiser(["1", "2"], "2") == "2"
    assert ta.pick_advertiser(["1", "2"], "9") == "1"
    assert ta.pick_store([{"store_id": "7"}], "") == "7"
    assert ta.pick_store([{"store_id": "7"}, {"store_id": "8"}], "8") == "8"
    assert ta.pick_store([{"store_id": "7"}, {"store_id": "8"}], "") == ""  # nhiều store: không đoán
    assert ta.pick_store([], "5") == "5"
