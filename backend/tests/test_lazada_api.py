from urllib.parse import parse_qs, urlparse

from app.api import lazada as lz
from app.connectors.lazada import sign


def test_auth_url(monkeypatch):
    monkeypatch.setattr(lz.settings, "lazada_app_key", "100")
    monkeypatch.setattr(lz.settings, "lazada_app_secret", "s")
    q = {k: v[0] for k, v in parse_qs(urlparse(lz.auth_url("https://x.com/oauth/lazada/callback")).query).items()}
    assert q == {"response_type": "code", "force_auth": "true",
                 "redirect_uri": "https://x.com/oauth/lazada/callback", "client_id": "100"}


def test_token_params_signed(monkeypatch):
    monkeypatch.setattr(lz.settings, "lazada_app_key", "100")
    monkeypatch.setattr(lz.settings, "lazada_app_secret", "s")
    p = lz.token_params("abc")
    sig = p.pop("sign")
    assert p["code"] == "abc" and sig == sign("s", lz.TOKEN_PATH, p)
