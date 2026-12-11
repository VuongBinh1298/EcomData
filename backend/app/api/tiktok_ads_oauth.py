"""TikTok Marketing API (TikTok API for Business) advertiser authorization.

/oauth/tiktok-ads/start -> business-api.tiktok.com/portal/auth -> callback?auth_code=..&state=..
-> POST /oauth2/access_token/ -> long-term access token + advertiser_ids.
Token/advertiser/store được lưu qua runtime_config (mã hoá Fernet) giống như nhập tay ở trang Cấu hình.
Chỉ gọi API đọc (advertiser/info, gmv_max/store/list).
"""
from __future__ import annotations

import asyncio
import html
import json
import logging
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app import runtime_config
from app.cache import bump_version
from app.config import settings
from app.connectors import registry, tiktok_ads
from app.db import SessionLocal
from app.models import MarketSignal, User
from app.security import require_admin

log = logging.getLogger(__name__)

PORTAL_AUTH = "https://business-api.tiktok.com/portal/auth"
TOKEN_URL = f"{tiktok_ads.BASE}/oauth2/access_token/"
STATE_TTL = 900

router = APIRouter(dependencies=[Depends(require_admin)])
_states: dict[str, float] = {}


def _redirect_url(request: Request) -> str:
    return str(request.url_for("tiktok_ads_callback"))


def _require_keys() -> None:
    if not (settings.tiktok_ads_app_id and settings.tiktok_ads_app_secret):
        raise HTTPException(400, "Chưa điền Marketing API App ID / App Secret ở trang Cấu hình → TikTok Ads")


def _new_state() -> str:
    now = time.time()
    for k in [k for k, t in _states.items() if now - t > STATE_TTL]:
        _states.pop(k, None)
    st = secrets.token_urlsafe(16)
    _states[st] = now
    return st


def _check_state(state: str) -> None:
    t = _states.pop(state, None)
    if t is None or time.time() - t > STATE_TTL:
        raise HTTPException(400, "Phiên uỷ quyền hết hạn hoặc không hợp lệ, hãy mở lại /oauth/tiktok-ads/start")


def auth_url(redirect: str, state: str) -> str:
    _require_keys()
    return f"{PORTAL_AUTH}?{urlencode({'app_id': settings.tiktok_ads_app_id, 'state': state, 'redirect_uri': redirect})}"


def pick_advertiser(ids: list[str], current: str) -> str:
    """Giữ advertiser đang cấu hình nếu nó nằm trong danh sách được uỷ quyền, ngược lại lấy cái đầu tiên."""
    return current if current in ids else (ids[0] if ids else "")


def pick_store(stores: list[dict], current: str) -> str:
    ids = [str(s.get("store_id")) for s in stores if s.get("store_id")]
    return current if current in ids else (ids[0] if len(ids) == 1 else current)


async def _get(c: httpx.AsyncClient, token: str, path: str, params: dict) -> dict:
    q = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items()}
    r = await c.get(f"{tiktok_ads.BASE}{path}", params=q, headers={"Access-Token": token})
    d = r.json()
    if d.get("code") != 0:
        raise RuntimeError(f"{path}: {d.get('code')} {d.get('message')}")
    return d.get("data", {})


async def exchange_code(code: str, username: str) -> dict:
    _require_keys()
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(TOKEN_URL, json={"app_id": settings.tiktok_ads_app_id,
                                          "secret": settings.tiktok_ads_app_secret, "auth_code": code})
        body = r.json()
        if body.get("code") != 0 or not (body.get("data") or {}).get("access_token"):
            raise HTTPException(400, f"TikTok từ chối mã: {body.get('code')} {body.get('message')}")
        d = body["data"]
        token = d["access_token"]
        adv_ids = [str(x) for x in d.get("advertiser_ids") or []]
        if not adv_ids:
            raise HTTPException(400, "Token hợp lệ nhưng chưa chọn tài khoản quảng cáo nào khi uỷ quyền")

        names: dict[str, str] = {}
        try:
            info = await _get(c, token, "/advertiser/info/", {"advertiser_ids": adv_ids, "fields": ["advertiser_id", "name"]})
            names = {str(x.get("advertiser_id")): x.get("name", "") for x in info.get("list", [])}
        except Exception as e:  # chỉ để hiển thị
            log.warning("tiktok ads advertiser/info failed: %s", e)

        adv = pick_advertiser(adv_ids, str(settings.tiktok_ads_advertiser_id or ""))
        stores, store_err = [], None
        try:
            sl = await _get(c, token, "/gmv_max/store/list/", {"advertiser_id": adv})
            stores = sl.get("store_list") or sl.get("list") or []
        except Exception as e:  # GMV Max store list là phần phụ: giữ store_id đang cấu hình
            store_err = str(e)
            log.warning("tiktok ads gmv_max/store/list failed: %s", e)
        store = pick_store(stores, str(settings.tiktok_ads_store_id or ""))

    await runtime_config.save({"tiktok_ads_access_token": token, "tiktok_ads_advertiser_id": adv,
                               **({"tiktok_ads_store_id": store} if store else {})}, username)
    registry.reset()
    await bump_version()
    asyncio.create_task(_first_sync())
    return {"advertiser_id": adv, "advertiser_name": names.get(adv, ""),
            "advertisers": [{"id": i, "name": names.get(i, "")} for i in adv_ids],
            "store_id": store, "stores": [{"id": str(s.get("store_id")), "name": s.get("store_name", "")} for s in stores],
            "store_error": store_err}


async def _first_sync() -> None:
    try:
        r = await tiktok_ads.sync(force=True)
        log.info("tiktok ads first sync after oauth: %s", r)
        await bump_version()
    except Exception:
        log.exception("tiktok ads first sync after oauth failed")


@router.get("/api/admin/oauth/tiktok-ads/status")
async def status(request: Request):
    async with SessionLocal() as s:
        mark = await s.get(MarketSignal, "_tiktok_ads_sync")
    return {"connected": tiktok_ads.enabled(), "redirect_url": _redirect_url(request),
            "app_id_set": bool(settings.tiktok_ads_app_id), "advertiser_id": settings.tiktok_ads_advertiser_id,
            "store_id": settings.tiktok_ads_store_id, "gmv_max_enabled": bool(tiktok_ads.enabled() and settings.tiktok_ads_store_id),
            "last_sync": mark.fetched_at if mark else None, "last_sync_info": mark.data if mark else None}


@router.get("/oauth/tiktok-ads/start")
async def start(request: Request):
    return RedirectResponse(auth_url(_redirect_url(request), _new_state()))


@router.get("/oauth/tiktok-ads/callback", response_class=HTMLResponse, name="tiktok_ads_callback")
async def callback(auth_code: str = "", code: str = "", state: str = "", admin: User = Depends(require_admin)):
    try:
        _check_state(state)
        if not (auth_code or code):
            raise HTTPException(400, "Thiếu 'auth_code' trong URL")
        info = await exchange_code(auth_code or code, admin.username)
        e = html.escape
        advs = "".join(f"<li>{e(a['id'])} {e(a['name'])}{' ← đang dùng' if a['id'] == info['advertiser_id'] else ''}</li>"
                       for a in info["advertisers"])
        if info["store_id"]:
            store = f"Store GMV Max: <b>{e(info['store_id'])}</b>"
        else:
            store = "⚠️ Chưa có Store ID GMV Max: điền ở Cấu hình → TikTok Ads để lấy dữ liệu GMV Max"
        if len(info["stores"]) > 1 and info["store_id"] not in [s["id"] for s in info["stores"]]:
            store += " (có nhiều store: " + ", ".join(e(f"{s['id']} {s['name']}") for s in info["stores"]) + ")"
        msg = (f"✅ Đã kết nối TikTok Ads. Tài khoản quảng cáo được uỷ quyền:<ul>{advs}</ul>{store}"
               "<p>Đang đồng bộ dữ liệu ads 30 ngày gần nhất ở nền (khoảng 1 phút). "
               "Đổi tài khoản/store ở Cấu hình → TikTok Ads nếu cần.</p>")
    except HTTPException as ex:
        msg = f"❌ {html.escape(str(ex.detail))}"
    return f"<!doctype html><meta charset=utf-8><body style='font-family:system-ui;padding:40px'>{msg}<p><a href='/ads'>Xem trang Ads</a> · <a href='/settings'>Về trang Cài đặt</a></body>"
