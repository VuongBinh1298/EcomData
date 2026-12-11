"""Lazada Open Platform: seller authorization (oauth/authorize -> code -> /auth/token/create).

Callback URL đăng ký trên app console phải trùng khớp chính xác với redirect_uri gửi đi.
"""
from __future__ import annotations

import html
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.cache import bump_version
from app.config import settings
from app.connectors.lazada import sign
from app.db import SessionLocal
from app.models import Credential
from app.security import require_admin

log = logging.getLogger(__name__)

AUTHORIZE_URL = "https://auth.lazada.com/oauth/authorize"
AUTH_REST = "https://auth.lazada.com/rest"
TOKEN_PATH = "/auth/token/create"

router = APIRouter(dependencies=[Depends(require_admin)])
public = APIRouter()


@public.post("/oauth/lazada/callback", include_in_schema=False)
async def callback_probe(request: Request) -> Response:
    """Lazada console kiểm tra Callback URL (và push) bằng POST: trả 200, chỉ ghi log."""
    body = await request.body()
    log.info("lazada POST callback: bytes=%s", len(body))
    return Response(status_code=200)


def _redirect_url(request: Request) -> str:
    return str(request.url_for("lazada_callback"))


def _require_keys() -> None:
    if not (settings.lazada_app_key and settings.lazada_app_secret):
        raise HTTPException(400, "Chưa điền Lazada App Key / App Secret ở trang Cấu hình")


def auth_url(redirect: str) -> str:
    _require_keys()
    q = {"response_type": "code", "force_auth": "true", "redirect_uri": redirect,
         "client_id": settings.lazada_app_key}
    return f"{AUTHORIZE_URL}?{urlencode(q)}"


def token_params(code: str) -> dict:
    p = {"app_key": settings.lazada_app_key, "timestamp": str(int(time.time() * 1000)),
         "sign_method": "sha256", "code": code}
    p["sign"] = sign(settings.lazada_app_secret, TOKEN_PATH, p)
    return p


async def exchange_code(code: str) -> dict:
    _require_keys()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(AUTH_REST + TOKEN_PATH, data=token_params(code))
    d = r.json()
    if str(d.get("code", "0")) != "0" or not d.get("access_token"):
        raise HTTPException(400, f"Lazada từ chối mã: {d.get('code')} {d.get('message')}")

    now = datetime.now(timezone.utc)
    sellers = d.get("country_user_info") or []
    vn = next((x for x in sellers if str(x.get("country", "")).lower() == "vn"), sellers[0] if sellers else {})
    async with SessionLocal() as s:
        cred = await s.get(Credential, "lazada") or Credential(platform="lazada")
        cred.access_token, cred.refresh_token = d["access_token"], d.get("refresh_token", "")
        cred.expires_at = now + timedelta(seconds=int(d.get("expires_in", 604800)))
        cred.extra = {"account": d.get("account"), "country": d.get("country") or vn.get("country"),
                      "seller_id": vn.get("seller_id"), "short_code": vn.get("short_code"),
                      "refresh_expires_at": (now + timedelta(seconds=int(d["refresh_expires_in"]))).isoformat()
                      if d.get("refresh_expires_in") else None,
                      "authorized_at": now.isoformat()}
        s.add(cred)
        await s.commit()
    await bump_version()
    return {"account": d.get("account"), "seller_id": vn.get("seller_id")}


@router.get("/api/admin/oauth/lazada/status")
async def status(request: Request):
    async with SessionLocal() as s:
        cred = await s.get(Credential, "lazada")
    base = {"source": settings.lazada_source, "redirect_url": _redirect_url(request)}
    if not cred or not cred.access_token:
        return {"connected": False, **base}
    return {"connected": True, "expires_at": cred.expires_at, **base,
            **{k: (cred.extra or {}).get(k) for k in ("account", "seller_id", "country", "refresh_expires_at",
                                                       "authorized_at")}}


@router.get("/oauth/lazada/start")
async def start(request: Request):
    return RedirectResponse(auth_url(_redirect_url(request)))


@router.get("/oauth/lazada/callback", response_class=HTMLResponse, name="lazada_callback")
async def callback(code: str = ""):
    try:
        if not code:
            raise HTTPException(400, "Thiếu 'code' trong URL")
        info = await exchange_code(code)
        name = info["account"] or info["seller_id"] or "Lazada"
        msg = (f"✅ Đã kết nối Lazada <b>{html.escape(str(name))}</b>. "
               "Đặt Nguồn dữ liệu Lazada = live ở trang Cấu hình để bắt đầu đồng bộ.")
    except HTTPException as e:
        msg = f"❌ {html.escape(str(e.detail))}"
    return f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;padding:40px'>{msg}<p><a href='/settings'>Về trang Cài đặt</a></body>"
