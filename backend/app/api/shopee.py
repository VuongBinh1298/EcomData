"""Shopee Open Platform v2: Live Push callback + shop authorization (auth_partner -> code -> tokens).

Live Push: Shopee kiểm tra (verify) URL bằng một POST; URL phải trả HTTP 200 với body rỗng.
Chữ ký push: Authorization = HMAC-SHA256(partner_key, callback_url + "|" + raw_body), hex.
App đồng bộ bằng polling nên push chỉ được ghi log, không xử lý dữ liệu.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import logging
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, RedirectResponse

from app.cache import bump_version
from app.config import settings
from app.connectors.shopee import ShopeeConnector, sign
from app.db import SessionLocal
from app.models import Credential
from app.security import require_admin

log = logging.getLogger(__name__)

AUTH_PATH = "/api/v2/shop/auth_partner"
TOKEN_PATH = "/api/v2/auth/token/get"

public = APIRouter()
router = APIRouter(dependencies=[Depends(require_admin)])


# ---- Live Push ---------------------------------------------------------------------------------
def push_signature_ok(partner_key: str, url: str, body: bytes, authorization: str) -> bool:
    if not (partner_key and authorization):
        return False
    expected = hmac.new(partner_key.encode(), url.encode() + b"|" + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, authorization.strip())


@public.post("/shopee/push", include_in_schema=False, name="shopee_push_alt")
@public.post("/api/shopee/push", include_in_schema=False, name="shopee_push")
async def push(request: Request) -> Response:
    body = await request.body()
    url = str(request.url)
    ok = push_signature_ok(settings.shopee_partner_key, url, body,
                           request.headers.get("authorization", ""))
    code = None
    try:
        code = (await request.json()).get("code") if body else None
    except Exception:
        pass
    log.info("shopee push: code=%s signature=%s bytes=%s", code, "ok" if ok else "unverified", len(body))
    return Response(status_code=200)  # Shopee yêu cầu 200 + body rỗng


# ---- Shop authorization ------------------------------------------------------------------------
def _redirect_url(request: Request) -> str:
    return str(request.url_for("shopee_callback"))


def _require_keys() -> None:
    if not (settings.shopee_partner_id and settings.shopee_partner_key):
        raise HTTPException(400, "Chưa điền Shopee Partner ID / Partner Key ở trang Cấu hình")


def auth_url(redirect: str) -> str:
    _require_keys()
    ts = int(time.time())
    q = {"partner_id": settings.shopee_partner_id, "timestamp": ts,
         "sign": sign(settings.shopee_partner_key, settings.shopee_partner_id, AUTH_PATH, ts), "redirect": redirect}
    return f"{settings.shopee_base_url}{AUTH_PATH}?{urlencode(q)}"


async def exchange_code(code: str, shop_id: int) -> dict:
    _require_keys()
    pid, key, ts = settings.shopee_partner_id, settings.shopee_partner_key, int(time.time())
    async with httpx.AsyncClient(base_url=settings.shopee_base_url, timeout=30) as c:
        r = await c.post(TOKEN_PATH, params={"partner_id": pid, "timestamp": ts, "sign": sign(key, pid, TOKEN_PATH, ts)},
                         json={"code": code, "shop_id": shop_id, "partner_id": pid})
    d = r.json()
    if d.get("error") or not d.get("access_token"):
        raise HTTPException(400, f"Shopee từ chối mã: {d.get('error')} {d.get('message')}")

    shop_name = None
    conn = ShopeeConnector(access_token=d["access_token"])
    conn.shop_id = shop_id
    try:
        info = await conn._get("/api/v2/shop/get_shop_info", {})
        shop_name = info.get("shop_name") if isinstance(info, dict) else None
    except Exception as e:  # tên shop chỉ để hiển thị, không chặn việc lưu token
        log.warning("shopee get_shop_info failed: %s", e)
    finally:
        await conn.aclose()

    async with SessionLocal() as s:
        cred = await s.get(Credential, "shopee") or Credential(platform="shopee")
        cred.access_token, cred.refresh_token = d["access_token"], d["refresh_token"]
        cred.expires_at = datetime.now(timezone.utc) + timedelta(seconds=int(d.get("expire_in", 14400)))
        cred.extra = {"shop_id": shop_id, "shop_name": shop_name,
                      "authorized_at": datetime.now(timezone.utc).isoformat()}
        s.add(cred)
        await s.commit()
    await bump_version()
    return {"shop_id": shop_id, "shop_name": shop_name}


@router.get("/api/admin/oauth/shopee/status")
async def status(request: Request):
    async with SessionLocal() as s:
        cred = await s.get(Credential, "shopee")
    base = {"source": settings.shopee_source, "redirect_url": _redirect_url(request),
            "push_url": str(request.url_for("shopee_push"))}
    if not cred or not cred.access_token:
        return {"connected": False, **base}
    return {"connected": True, "expires_at": cred.expires_at, **base,
            **{k: (cred.extra or {}).get(k) for k in ("shop_id", "shop_name", "authorized_at")}}


@router.get("/oauth/shopee/start")
async def start(request: Request):
    return RedirectResponse(auth_url(_redirect_url(request)))


@router.get("/oauth/shopee/callback", response_class=HTMLResponse, name="shopee_callback")
async def callback(code: str = "", shop_id: int = 0):
    try:
        if not code or not shop_id:
            raise HTTPException(400, "Thiếu 'code' hoặc 'shop_id' trong URL (cần uỷ quyền bằng tài khoản shop, không phải main account)")
        info = await exchange_code(code, shop_id)
        name = info["shop_name"] or info["shop_id"]
        msg = (f"✅ Đã kết nối Shopee shop <b>{html.escape(str(name))}</b>. "
               "Đặt Nguồn dữ liệu Shopee = live ở trang Cấu hình để bắt đầu đồng bộ.")
    except HTTPException as e:
        msg = f"❌ {html.escape(str(e.detail))}"
    return f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;padding:40px'>{msg}<p><a href='/settings'>Về trang Cài đặt</a></body>"
