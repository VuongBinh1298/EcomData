"""TikTok Marketing API (business-api.tiktok.com) — ad spend incl. GMV Max, trending hashtags, GMV Max
budget/ROAS recommendation. Needs a Marketing API app + long-lived access token (separate from TikTok Shop).
Read-only calls only."""
from __future__ import annotations

import json
import logging
from datetime import date, datetime, timedelta, timezone

import httpx
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert

from app.config import settings
from app.db import SessionLocal
from app.models import AdPerfDaily, AdSpend, GmvmaxVideo, GmvmaxVideoDaily, MarketSignal

log = logging.getLogger(__name__)
BASE = "https://business-api.tiktok.com/open_api/v1.3"
EVERY = timedelta(hours=6)


def enabled() -> bool:
    return bool(settings.tiktok_ads_access_token and settings.tiktok_ads_advertiser_id)


async def _get(client: httpx.AsyncClient, path: str, params: dict) -> dict:
    q = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in params.items()}
    r = await client.get(f"{BASE}{path}", params=q, headers={"Access-Token": settings.tiktok_ads_access_token})
    d = r.json()
    if d.get("code") != 0:
        raise RuntimeError(f"TikTok Ads {path}: {d.get('code')} {d.get('message')}")
    return d.get("data", {})


async def _paged_report(client, path: str, params: dict) -> list[dict]:
    rows, page = [], 1
    while True:
        d = await _get(client, path, {**params, "page": page, "page_size": 1000})
        rows += d.get("list", [])
        if page >= (d.get("page_info") or {}).get("total_page", 1):
            return rows
        page += 1

BASIC_METRICS = ["spend", "impressions", "clicks", "conversion", "video_play_actions", "video_watched_2s", "video_watched_6s"]


async def _names(c, path: str, id_key: str, name_key: str, adv: str) -> dict[str, str]:
    """campaign/ad id → tên (chỉ đọc)."""
    rows = await _paged_report(c, path, {"advertiser_id": adv})
    return {str(r[id_key]): r.get(name_key, "") for r in rows if r.get(id_key) is not None}

def _video_fields(m: dict) -> dict:
    """Trường chung của một dòng video GMV Max (period hoặc theo ngày). Tỷ lệ API trả theo % → lưu theo tỷ lệ 0–1."""
    rate = lambda k: (_f(m.get(k)) / 100) if _f(m.get(k)) is not None else None
    return {"title": (m.get("title") or "")[:512], "creator": (m.get("tt_account_name") or "")[:128],
            "content_type": m.get("shop_content_type") or "", "delivery_status": m.get("creative_delivery_status") or "",
            "cost": _f(m.get("cost")) or 0.0, "orders": _f(m.get("orders")) or 0.0,
            "gross_revenue": _f(m.get("gross_revenue")) or 0.0, "roi": _f(m.get("roi")),
            "cost_per_order": _f(m.get("cost_per_order")), "product_impressions": _f(m.get("product_impressions")) or 0.0,
            "product_clicks": _f(m.get("product_clicks")) or 0.0, "product_click_rate": rate("product_click_rate"),
            "ad_click_rate": rate("ad_click_rate"), "ad_conversion_rate": rate("ad_conversion_rate"),
            "view_2s_rate": rate("ad_video_view_rate_2s"), "view_6s_rate": rate("ad_video_view_rate_6s"),
            "view_p100_rate": rate("ad_video_view_rate_p100"), "synced_at": datetime.now(timezone.utc)}


def _chunks_days(start: date, end: date, n: int = 30):
    """Tách khoảng ngày thành các đoạn ≤ n ngày (giới hạn của báo cáo theo stat_time_day)."""
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=n - 1), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


async def _gmv_campaign_items(c, adv: str, store: str, start: date, end: date) -> list[tuple[str, list[str]]]:
    """(campaign_id, [item_group_id]) cho các campaign có chi trong khoảng ngày."""
    rng = {"start_date": start.isoformat(), "end_date": end.isoformat()}
    camps = await _paged_report(c, "/gmv_max/report/get/", {
        "advertiser_id": adv, "store_ids": [store], "dimensions": ["campaign_id"], "metrics": ["campaign_name", "cost"],
        "filtering": {"campaign_statuses": ["STATUS_ALL"]}, **rng})
    out = []
    for camp in camps:
        cid = str(camp["dimensions"]["campaign_id"])
        if (_f(camp["metrics"].get("cost")) or 0) <= 0:
            continue
        groups = await _paged_report(c, "/gmv_max/report/get/", {
            "advertiser_id": adv, "store_ids": [store], "dimensions": ["item_group_id"], "metrics": ["cost"],
            "filtering": {"campaign_ids": [cid]}, **rng})
        gids = [str(g["dimensions"]["item_group_id"]) for g in groups if g.get("dimensions", {}).get("item_group_id")]
        if gids:
            out.append((cid, gids))
    return out


async def sync_gmvmax_video_daily(c, adv: str, store: str, start: date, end: date) -> int:
    """Video GMV Max theo ngày (item_id + stat_time_day), chia đoạn 30 ngày. Chỉ đọc. Upsert theo (ngày, campaign, video)."""
    if not store:
        return 0
    rows = []
    for cid, gids in await _gmv_campaign_items(c, adv, store, start, end):
        for cs, ce in _chunks_days(start, end):
            vids = await _paged_report(c, "/gmv_max/report/get/", {
                "advertiser_id": adv, "store_ids": [store], "dimensions": ["item_id", "stat_time_day"],
                "metrics": GMV_VIDEO_METRICS, "filtering": {"campaign_ids": [cid], "item_group_ids": gids},
                "start_date": cs.isoformat(), "end_date": ce.isoformat()})
            for v in vids:
                d = v["dimensions"]
                rows.append({"day": date.fromisoformat(d["stat_time_day"][:10]), "campaign_id": cid,
                             "item_id": str(d["item_id"]), **_video_fields(v.get("metrics", {}))})
    if not rows:
        return 0
    async with SessionLocal() as s:
        for i in range(0, len(rows), 1000):
            stmt = insert(GmvmaxVideoDaily).values(rows[i:i + 1000])
            keep = ("title",)  # bản theo ngày có lúc để trống tiêu đề: không ghi đè tiêu đề đã có
            cols = [k for k in rows[0] if k not in ("day", "campaign_id", "item_id") + keep]
            set_ = {k: getattr(stmt.excluded, k) for k in cols}
            set_["title"] = func.coalesce(func.nullif(stmt.excluded.title, ""), GmvmaxVideoDaily.title)
            await s.execute(stmt.on_conflict_do_update(index_elements=["day", "campaign_id", "item_id"], set_=set_))
        await s.commit()
    return len(rows)


GMV_BACKFILL_FROM = date(2026, 11, 1)  # campaign GMV Max đầu tiên có chi từ đầu tháng 11/2026


async def run_gmvmax_daily() -> dict:
    """Job 07:00 mỗi ngày: kéo 3 ngày gần nhất (hôm qua và 2 ngày trước để bắt đơn ghi nhận muộn).
    Lần đầu (bảng rỗng) backfill từ GMV_BACKFILL_FROM."""
    from sqlalchemy import func as sfunc, select as sselect
    if not enabled() or not settings.tiktok_ads_store_id:
        return {"skipped": "chưa cấu hình TikTok Marketing API hoặc Store ID"}
    adv, store = settings.tiktok_ads_advertiser_id, settings.tiktok_ads_store_id
    end = datetime.now(settings.tz).date() - timedelta(days=1)
    async with SessionLocal() as s:
        has = await s.scalar(sselect(sfunc.count()).select_from(GmvmaxVideoDaily))
    start = end - timedelta(days=2) if has else GMV_BACKFILL_FROM
    async with httpx.AsyncClient(timeout=60) as c:
        n = await sync_gmvmax_video_daily(c, adv, store, start, end)
    return {"from": start.isoformat(), "to": end.isoformat(), "rows": n}


async def sync_breakdown(c, adv: str, store: str, start: date, end: date) -> int:
    """Hiệu quả theo campaign và video (ad) cho BASIC; theo campaign cho GMV Max. Ghi ad_perf_daily (upsert idempotent)."""
    cname = await _names(c, "/campaign/get/", "campaign_id", "campaign_name", adv)
    aname = await _names(c, "/ad/get/", "ad_id", "ad_name", adv)
    out: dict[tuple, dict] = {}

    def row(day, channel, cid, aid):
        return out.setdefault((day, channel, cid, aid), {
            "day": day, "channel": channel, "campaign_id": cid, "ad_id": aid,
            "campaign_name": cname.get(cid, ""), "ad_name": aname.get(aid, ""),
            "spend": 0.0, "revenue": 0.0, "orders": 0.0, "impressions": 0.0, "clicks": 0.0,
            "conversions": 0.0, "video_views": 0.0, "video_2s": 0.0, "video_6s": 0.0, "source": "api"})

    basic = await _paged_report(c, "/report/integrated/get/", {
        "advertiser_id": adv, "report_type": "BASIC", "data_level": "AUCTION_AD",
        "dimensions": ["campaign_id", "ad_id", "stat_time_day"], "metrics": BASIC_METRICS,
        "start_date": start.isoformat(), "end_date": end.isoformat()})
    for r in basic:
        d = r["dimensions"]
        m = r["metrics"]
        x = row(date.fromisoformat(d["stat_time_day"][:10]), "basic", str(d["campaign_id"]), str(d["ad_id"]))
        x["spend"] += float(m.get("spend", 0)); x["impressions"] += float(m.get("impressions", 0))
        x["clicks"] += float(m.get("clicks", 0)); x["conversions"] += float(m.get("conversion", 0))
        x["video_views"] += float(m.get("video_play_actions", 0))
        x["video_2s"] += float(m.get("video_watched_2s", 0)); x["video_6s"] += float(m.get("video_watched_6s", 0))
    if store:
        gm = await _paged_report(c, "/gmv_max/report/get/", {
            "advertiser_id": adv, "store_ids": [store], "dimensions": ["campaign_id", "stat_time_day"],
            "metrics": ["cost", "gross_revenue", "orders"], "start_date": start.isoformat(), "end_date": end.isoformat()})
        for r in gm:
            d = r["dimensions"]
            m = r["metrics"]
            x = row(date.fromisoformat(d["stat_time_day"][:10]), "gmvmax", str(d["campaign_id"]), "")
            x["spend"] += float(m.get("cost", 0)); x["revenue"] += float(m.get("gross_revenue", 0)); x["orders"] += float(m.get("orders", 0))
    if not out:
        return 0
    async with SessionLocal() as s:
        vals = list(out.values())
        for i in range(0, len(vals), 1000):
            stmt = insert(AdPerfDaily).values(vals[i:i + 1000])
            cols = ("campaign_name", "ad_name", "spend", "revenue", "orders", "impressions", "clicks", "conversions",
                    "video_views", "video_2s", "video_6s", "source")
            stmt = stmt.on_conflict_do_update(index_elements=["day", "channel", "campaign_id", "ad_id"],
                                              set_={k: getattr(stmt.excluded, k) for k in cols})
            await s.execute(stmt)
        await s.commit()
    return len(out)

GMV_VIDEO_METRICS = ["title", "tt_account_name", "shop_content_type", "creative_delivery_status", "cost", "orders", "gross_revenue",
                     "roi", "cost_per_order", "product_impressions", "product_clicks", "product_click_rate", "ad_click_rate",
                     "ad_conversion_rate", "ad_video_view_rate_2s", "ad_video_view_rate_6s", "ad_video_view_rate_p100"]


def _f(x):
    """Chuỗi số của API → float; rỗng → None."""
    try:
        return None if x in (None, "", "-") else float(x)
    except (TypeError, ValueError):
        return None


async def sync_gmvmax_videos(c, adv: str, store: str, start: date, end: date) -> int:
    """Video GMV Max gộp theo cửa sổ (1 dòng/video). Chỉ đọc. Các chỉ số đều là trường API trả về."""
    if not store:
        return 0
    rng = {"start_date": start.isoformat(), "end_date": end.isoformat()}
    rows = []
    for cid, gids in await _gmv_campaign_items(c, adv, store, start, end):
        vids = await _paged_report(c, "/gmv_max/report/get/", {
            "advertiser_id": adv, "store_ids": [store], "dimensions": ["item_id"], "metrics": GMV_VIDEO_METRICS,
            "filtering": {"campaign_ids": [cid], "item_group_ids": gids}, **rng})
        for v in vids:
            rows.append({"window_start": start, "window_end": end, "campaign_id": cid, "item_id": str(v["dimensions"]["item_id"]),
                         **_video_fields(v.get("metrics", {}))})
    if not rows:
        return 0
    async with SessionLocal() as s:
        for i in range(0, len(rows), 1000):
            stmt = insert(GmvmaxVideo).values(rows[i:i + 1000])
            cols = [k for k in rows[0] if k not in ("window_start", "window_end", "campaign_id", "item_id")]
            stmt = stmt.on_conflict_do_update(index_elements=["window_start", "window_end", "campaign_id", "item_id"],
                                              set_={k: getattr(stmt.excluded, k) for k in cols})
            await s.execute(stmt)
        await s.commit()
    return len(rows)


async def sync(force: bool = False) -> dict:
    if not enabled():
        return {"skipped": "chưa cấu hình TikTok Marketing API"}
    async with SessionLocal() as s:
        mark = await s.get(MarketSignal, "_tiktok_ads_sync")
        if not force and mark and mark.fetched_at and datetime.now(timezone.utc) - mark.fetched_at < EVERY:
            return {"skipped": "đã đồng bộ trong 6 giờ qua"}
    adv, store = settings.tiktok_ads_advertiser_id, settings.tiktok_ads_store_id
    end = datetime.now(settings.tz).date() - timedelta(days=1)
    start = end - timedelta(days=29)
    days: dict[date, dict] = {}
    async with httpx.AsyncClient(timeout=30) as c:
        basic = await _paged_report(c, "/report/integrated/get/", {
            "advertiser_id": adv, "report_type": "BASIC", "data_level": "AUCTION_ADVERTISER",
            "dimensions": ["stat_time_day"], "metrics": ["spend", "impressions", "clicks"],
            "start_date": start.isoformat(), "end_date": end.isoformat()})
        for r in basic:
            d = date.fromisoformat(r["dimensions"]["stat_time_day"][:10])
            m = r["metrics"]
            x = days.setdefault(d, {"amount": 0.0, "attributed_gmv": 0.0, "gmvmax_cost": 0.0, "impressions": 0.0, "clicks": 0.0})
            x["amount"] += float(m.get("spend", 0)); x["impressions"] += float(m.get("impressions", 0))
            x["clicks"] += float(m.get("clicks", 0))
        if store:
            gm = await _paged_report(c, "/gmv_max/report/get/", {
                "advertiser_id": adv, "store_ids": [store], "dimensions": ["stat_time_day"],
                "metrics": ["cost", "gross_revenue", "orders"], "start_date": start.isoformat(), "end_date": end.isoformat()})
            for r in gm:
                d = date.fromisoformat(r["dimensions"]["stat_time_day"][:10])
                m = r["metrics"]
                x = days.setdefault(d, {"amount": 0.0, "attributed_gmv": 0.0, "gmvmax_cost": 0.0, "impressions": 0.0, "clicks": 0.0})
                x["amount"] += float(m.get("cost", 0)); x["attributed_gmv"] += float(m.get("gross_revenue", 0))
                x["gmvmax_cost"] += float(m.get("cost", 0))
        breakdown_rows, breakdown_err = 0, None
        try:
            breakdown_rows = await sync_breakdown(c, adv, store, start, end)
        except Exception as e:  # enrichment: không chặn phần ngày/tổng
            breakdown_err = str(e)
            log.warning("tiktok ads breakdown failed: %s", e)
        gm_video_rows = 0
        try:
            gm_video_rows = await sync_gmvmax_videos(c, adv, store, start, end)
        except Exception as e:  # enrichment: không chặn phần ngày/tổng
            log.warning("gmv max video sync failed: %s", e)
        signals = {}
        try:
            t = await _get(c, "/discovery/trending_list/", {"advertiser_id": adv, "discovery_type": "HASHTAG",
                                                             "country_code": "VN", "category_name": "FOOD_AND_BEVERAGE",
                                                             "date_range": "30DAY"})
            signals["tiktok_trending_food_vn"] = {"country": "VN", "category": "FOOD_AND_BEVERAGE", "date_range": "30DAY",
                "as_of": end.isoformat(), "hashtags": [{"rank": int(h["rank_position"]), "hashtag": h["hashtag_name"],
                "views": h.get("views"), "posts": h.get("posts"), "rank_change": h.get("rank_change")} for h in t.get("list", [])]}
            if store:
                b = await _get(c, "/gmv_max/bid/recommend/", {"advertiser_id": adv, "store_id": store,
                                                              "shopping_ads_type": "PRODUCT", "optimization_goal": "VALUE"})
                signals["tiktok_gmv_max_recommend"] = {"platform": "tiktok", "daily_budget": b.get("budget"),
                                                       "roas_target": b.get("roas_bid"), "as_of": end.isoformat()}
        except Exception as e:  # market signals are best-effort
            log.warning("tiktok market signals failed: %s", e)
    now = datetime.now(timezone.utc)
    async with SessionLocal() as s:
        if days:
            stmt = insert(AdSpend).values([{"day": d, "platform": "tiktok", "source": "api", **v} for d, v in days.items()])
            stmt = stmt.on_conflict_do_update(index_elements=["day", "platform"], set_={
                k: getattr(stmt.excluded, k) for k in ("amount", "attributed_gmv", "gmvmax_cost", "impressions", "clicks", "source")},
                where=AdSpend.source != "manual")
            await s.execute(stmt)
        for k, v in {**signals, "_tiktok_ads_sync": {"days": len(days)}}.items():
            stmt = insert(MarketSignal).values(key=k, data=v, source="TikTok Marketing API", fetched_at=now)
            await s.execute(stmt.on_conflict_do_update(index_elements=["key"], set_={"data": stmt.excluded.data,
                            "source": stmt.excluded.source, "fetched_at": stmt.excluded.fetched_at}))
        await s.commit()
    return {"days": len(days), "signals": list(signals), "breakdown_rows": breakdown_rows, "breakdown_error": breakdown_err, "gmv_video_rows": gm_video_rows}
