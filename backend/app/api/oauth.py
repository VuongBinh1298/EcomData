"""TikTok Shop seller authorization: exchange auth_code -> tokens, discover shop_cipher, persist."""
from __future__ import annotations

import html
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.cache import bump_version
from app.config import settings
from app.connectors.tiktok import TikTokConnector
from app.db import SessionLocal
from app.models import Credential
from app.security import require_admin

router = APIRouter(dependencies=[Depends(require_admin)])
TOKEN_URL = "https://auth.tiktok-shops.com/api/v2/token/get"


def _extract_code(value: str) -> str:
    """Accept either the bare auth_code or the full redirect URL the browser landed on."""
    value = value.strip()
    if value.startswith("http"):
        q = parse_qs(urlparse(value).query)
        value = (q.get("code") or q.get("auth_code") or [""])[0]
    if not value:
        raise HTTPException(400, "Không tìm thấy mã 'code' trong URL")
    return value


def shop_error_message(err: str) -> str:
    """Map a TikTok error raised while listing shops to a message the admin can act on."""
    if "105005" in err:
        return ("App chưa được cấp scope cần thiết. Thêm scope cho app trên Partner Center, "
                "rồi ủy quyền lại shop để lấy mã mới.")
    return f"Không lấy được danh sách shop từ TikTok: {err}"


async def exchange_code(code: str) -> dict:
    if not (settings.tiktok_app_key and settings.tiktok_app_secret):
        raise HTTPException(400, "Chưa điền TIKTOK_APP_KEY / TIKTOK_APP_SECRET trong .env")
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.get(TOKEN_URL, params={
            "app_key": settings.tiktok_app_key, "app_secret": settings.tiktok_app_secret,
            "auth_code": code, "grant_type": "authorized_code",
        })
    body = r.json()
    if body.get("code") != 0:
        raise HTTPException(400, f"TikTok từ chối mã: {body.get('code')} {body.get('message')}")
    d = body["data"]

    # discover the authorized shop(s) and their cipher
    conn = TikTokConnector(access_token=d["access_token"])
    conn.cipher = ""
    try:
        shops = (await conn._call("GET", "/authorization/202309/shops")).get("shops", [])
    except RuntimeError as e:
        # Token was issued but the shop lookup was refused: return a readable error instead of 500.
        raise HTTPException(400, shop_error_message(str(e))) from e
    finally:
        await conn.aclose()
    if not shops:
        raise HTTPException(400, "Token hợp lệ nhưng không có shop nào được uỷ quyền")
    shop = shops[0]

    async with SessionLocal() as s:
        cred = await s.get(Credential, "tiktok") or Credential(platform="tiktok")
        cred.access_token, cred.refresh_token = d["access_token"], d["refresh_token"]
        exp = d.get("access_token_expire_in")
        cred.expires_at = (datetime.fromtimestamp(int(exp), timezone.utc) if exp
                           else datetime.now(timezone.utc) + timedelta(days=7))
        cred.extra = {"shop_cipher": shop.get("cipher"), "shop_id": shop.get("id"), "shop_name": shop.get("name"),
                      "shop_code": shop.get("code"), "region": shop.get("region"), "seller_name": d.get("seller_name"),
                      "all_shops": [{"id": x.get("id"), "name": x.get("name")} for x in shops],
                      "authorized_at": datetime.now(timezone.utc).isoformat()}
        s.add(cred)
        await s.commit()
    await bump_version()
    return {"shop_name": shop.get("name"), "shop_id": shop.get("id"), "shops": len(shops)}


class CodeIn(BaseModel):
    code: str


@router.post("/api/admin/oauth/tiktok/exchange")
async def exchange(body: CodeIn):
    return await exchange_code(_extract_code(body.code))


@router.get("/api/admin/oauth/tiktok/status")
async def status():
    async with SessionLocal() as s:
        cred = await s.get(Credential, "tiktok")
    if not cred or not cred.access_token:
        return {"connected": False, "source": settings.tiktok_source}
    return {"connected": True, "source": settings.tiktok_source, "expires_at": cred.expires_at,
            **{k: (cred.extra or {}).get(k) for k in ("shop_name", "shop_id", "seller_name", "authorized_at")}}


@router.get("/oauth/tiktok/callback", response_class=HTMLResponse)
async def callback(code: str = "", state: str = ""):
    try:
        info = await exchange_code(_extract_code(code))
        msg = f"✅ Đã kết nối shop <b>{html.escape(str(info['shop_name']))}</b>. App sẽ đồng bộ ở lần sync kế tiếp."
    except HTTPException as e:
        msg = f"❌ {html.escape(str(e.detail))}"
    return f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;padding:40px'>{msg}<p><a href='/settings'>Về trang Cài đặt</a></body>"
