"""Loads frames from Postgres (memoized per data version) and serves cached analytics."""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone

import polars as pl
from sqlalchemy import func, select, text

from app.analytics import core
from app.cache import cached, data_version
from app.config import settings
from app.db import SessionLocal

TZ = settings.timezone
LOOKBACK_DAYS = 400
_frames: dict[str, object] = {"version": None}
_frames_lock = asyncio.Lock()

# _load ghép cột theo THỨ TỰ của SCHEMAS: thứ tự các cột số trong SELECT phải khớp SCHEMAS["orders"]
Q_ORDERS = """select platform, order_id, status, buyer_id, created_at, delivered_at, gross_amount, seller_discount,
  commission_fee, transaction_fee, service_fee, shipping_fee_seller, escrow_amount, platform_discount, buyer_shipping_fee
  from orders where created_at >= :since"""
Q_ITEMS = """select i.platform, i.order_id, i.sku, i.product_name, i.quantity, i.unit_price
  from order_items i join orders o using (platform, order_id) where o.created_at >= :since"""
Q_SETTLE = "select platform, order_id, amount, settled_at from settlements where settled_at >= :since"
Q_COSTS = "select sku, cost_price from product_costs"
Q_ALIAS = "select alias_sku, sku from product_cost_alias"
Q_ADS = "select day, platform, amount, attributed_gmv, source, gmvmax_cost, impressions, clicks from ad_spend"
Q_TRAFFIC = "select platform, day, source, gmv, impressions, page_views, visitors, buyers from traffic_daily where day >= :d"
Q_SNAP = "select platform, sku, name, price, stock, views_30d, rating from product_snapshot"

SCHEMAS = {
    "orders": {"platform": pl.String, "order_id": pl.String, "status": pl.String, "buyer_id": pl.String,
               "created_at": pl.Datetime("us", "UTC"), "delivered_at": pl.Datetime("us", "UTC"),
               **{c: pl.Float64 for c in ("gross_amount", "seller_discount", "commission_fee", "transaction_fee",
                                          "service_fee", "shipping_fee_seller", "escrow_amount", "platform_discount",
                                          "buyer_shipping_fee")}},
    "items": {"platform": pl.String, "order_id": pl.String, "sku": pl.String, "product_name": pl.String,
              "quantity": pl.Int64, "unit_price": pl.Float64},
    "settlements": {"platform": pl.String, "order_id": pl.String, "amount": pl.Float64,
                    "settled_at": pl.Datetime("us", "UTC")},
    "costs": {"sku": pl.String, "cost_price": pl.Float64},
    "aliases": {"alias_sku": pl.String, "sku": pl.String},
    "ads": {"day": pl.Date, "platform": pl.String, "amount": pl.Float64, "attributed_gmv": pl.Float64, "source": pl.String,
           "gmvmax_cost": pl.Float64, "impressions": pl.Float64, "clicks": pl.Float64},
    "traffic": {"platform": pl.String, "day": pl.Date, "source": pl.String,
                **{c: pl.Float64 for c in ("gmv", "impressions", "page_views", "visitors", "buyers")}},
    "snapshot": {"platform": pl.String, "sku": pl.String, "name": pl.String, "price": pl.Float64, "stock": pl.Float64,
                 "views_30d": pl.Float64, "rating": pl.Float64},
}


async def _load(session, sql: str, name: str, **params) -> pl.DataFrame:
    rows = (await session.execute(text(sql), params)).all()
    return pl.DataFrame([tuple(r) for r in rows], schema=SCHEMAS[name], orient="row")


PLATFORM_ORDER = ("tiktok", "shopee", "lazada")


def connected_platforms() -> tuple[str, ...]:
    """Platforms whose data is real (source = live). Mock/off platforms never enter KPIs."""
    from app.connectors.registry import source_of
    return tuple(p for p in PLATFORM_ORDER if source_of(p) == "live")


def only_platforms(df: pl.DataFrame, platforms: tuple[str, ...]) -> pl.DataFrame:
    return df.filter(pl.col("platform").is_in(list(platforms)))


async def frames() -> dict:
    ver = await data_version()
    async with _frames_lock:
        if _frames["version"] == ver and ver != "nocache":
            return _frames
        since = datetime.now(timezone.utc) - timedelta(days=LOOKBACK_DAYS)
        async with SessionLocal() as s:
            o = await _load(s, Q_ORDERS, "orders", since=since)
            i = await _load(s, Q_ITEMS, "items", since=since)
            st = await _load(s, Q_SETTLE, "settlements", since=since - timedelta(days=60))
            c = await _load(s, Q_COSTS, "costs")
            al = await _load(s, Q_ALIAS, "aliases")
            a = await _load(s, Q_ADS, "ads")
            tr = await _load(s, Q_TRAFFIC, "traffic", d=(since - timedelta(days=1)).date())
            sn = await _load(s, Q_SNAP, "snapshot")
            sig = {r[0]: {"data": r[1], "source": r[2], "fetched_at": r[3]} for r in
                   (await s.execute(text("select key, data, source, fetched_at from market_signals"))).all()}
        # Only connected (live) platforms feed statistics; mock/unconnected sources are excluded here.
        keep = connected_platforms()
        o, i, st, a, tr, sn = (only_platforms(df, keep) for df in (o, i, st, a, tr, sn))
        facts = await asyncio.to_thread(core.fact_lines, o, i, st, c, TZ, al)
        _frames.update(version=ver, orders=o, items=i, settlements=st, costs=c, aliases=al, ads=a, traffic=tr, snapshot=sn, signals=sig, facts=facts)
        return _frames


def _now():
    return datetime.now(timezone.utc)


def today():
    return datetime.now(settings.tz).date()


def default_range(days: int = 30) -> tuple[date, date]:
    t = today()
    return t - timedelta(days=days - 1), t


def _k(*parts) -> str:
    return ":".join(str(p) for p in parts)


async def get_ads_channels(start: date, end: date):
    async def run():
        f = await frames()
        return await asyncio.to_thread(core.ads_channels, f["ads"], start, end, float(thresholds()["min_roas"]))
    return await cached(_k("ads_channels", start, end), run)


PERF_SCHEMA = {"day": pl.Date, "channel": pl.String, "campaign_id": pl.String, "campaign_name": pl.String, "ad_id": pl.String,
               "ad_name": pl.String, **{c: pl.Float64 for c in ("spend", "revenue", "orders", "impressions", "clicks", "conversions",
                                                                 "video_views", "video_2s", "video_6s")}}


async def get_ad_breakdown(start: date, end: date):
    """Campaign → video (ad) theo channel, từ ad_perf_daily (đồng bộ TikTok Marketing API). Cache theo data version."""
    min_roas = float(thresholds()["min_roas"])

    async def run():
        async with SessionLocal() as s:
            rows = (await s.execute(text(
                "select day, channel, campaign_id, campaign_name, ad_id, ad_name, spend, revenue, orders, impressions, clicks, "
                "conversions, video_views, video_2s, video_6s from ad_perf_daily where day between :a and :b"),
                {"a": start, "b": end})).all()
        perf = pl.DataFrame([tuple(r) for r in rows], schema=PERF_SCHEMA, orient="row") if rows else None
        res = await asyncio.to_thread(core.ad_breakdown, perf, start, end, min_roas)
        gm_videos, window = await _gmvmax_videos(min_roas)
        for ch in res["channels"]:
            if ch["channel"] == "gmvmax":
                for c in ch["campaigns"]:
                    c["videos"] = gm_videos.get(c["campaign_id"], [])
                    c["video_count"] = len(c["videos"])
                ch["video_window"] = window
        return res
    return await cached(_k("ad_breakdown", start, end, min_roas), run)


async def _gmvmax_videos(min_roas: float):
    """Video GMV Max của cửa sổ đồng bộ gần nhất (số liệu tích luỹ từ API, không theo ngày)."""
    from app.models import GmvmaxVideo

    async with SessionLocal() as s:
        last = await s.scalar(select(func.max(GmvmaxVideo.window_end)))
        if last is None:
            return {}, None
        rows = (await s.execute(text(
            "select window_start, window_end, campaign_id, item_id, title, creator, content_type, delivery_status, cost, orders, "
            "gross_revenue, roi, cost_per_order, product_impressions, product_clicks, product_click_rate, ad_click_rate, "
            "ad_conversion_rate, view_2s_rate, view_6s_rate, view_p100_rate from gmvmax_video where window_end = :e"), {"e": last})).all()
        win = (rows[0][0], rows[0][1]) if rows else (None, last)
    cols = ["window_start", "window_end", "campaign_id", "item_id", "title", "creator", "content_type", "delivery_status", "cost",
            "orders", "gross_revenue", "roi", "cost_per_order", "product_impressions", "product_clicks", "product_click_rate",
            "ad_click_rate", "ad_conversion_rate", "view_2s_rate", "view_6s_rate", "view_p100_rate"]
    schema = {c: (pl.Date if c.startswith("window") else pl.String if c in ("campaign_id", "item_id", "title", "creator", "content_type", "delivery_status") else pl.Float64) for c in cols}
    df = pl.DataFrame([tuple(r) for r in rows], schema=schema, orient="row")
    return core.gmvmax_video_rows(df, min_roas), {"start": win[0], "end": win[1]}


async def get_gmvmax_change_compare(change_id: int):
    """So ROI video GMV Max trước/sau một mốc điều chỉnh. Không cache: dữ liệu nhỏ, cần đúng ngay sau khi ghi mốc."""
    from app.models import AdChangeEvent, GmvmaxVideoDaily

    async with SessionLocal() as s:
        ev = await s.get(AdChangeEvent, change_id)
        if ev is None:
            return None
        b0 = ev.day - timedelta(days=core.CHANGE_BEFORE_DAYS)
        a1 = ev.day + timedelta(days=core.CHANGE_AFTER_DAYS - 1)
        rows = (await s.execute(text(
            "select day, campaign_id, item_id, title, cost, gross_revenue, orders from gmvmax_video_daily "
            "where day between :a and :b"), {"a": b0, "b": a1})).all()
    schema = {"day": pl.Date, "campaign_id": pl.String, "item_id": pl.String, "title": pl.String,
              "cost": pl.Float64, "gross_revenue": pl.Float64, "orders": pl.Float64}
    df = pl.DataFrame([tuple(r) for r in rows], schema=schema, orient="row") if rows else None
    res = await asyncio.to_thread(core.video_before_after, df, ev.day, today())
    return {**res, "event": {"id": ev.id, "day": ev.day, "note": ev.note}}


async def get_ads_monitor():
    """So sánh tuần + target + cảnh báo giảm bất thường cho từng channel (không gộp). Cache theo data version."""
    min_roas = float(thresholds()["min_roas"])

    async def run():
        f = await frames()
        return await asyncio.to_thread(core.ads_monitor, f["ads"], today(), min_roas)
    return await cached(_k("ads_monitor", today(), min_roas), run)


async def get_overview(start: date, end: date):
    async def run():
        f = await frames()
        return await asyncio.to_thread(core.overview, f["facts"], start, end, f["ads"], f["traffic"])
    return await cached(_k("overview", start, end), run)


async def get_products(start: date, end: date):
    async def run():
        f = await frames()
        return await asyncio.to_thread(core.product_performance, f["facts"], start, end)
    return await cached(_k("products", start, end), run)


async def get_pnl(start: date, end: date, period: str):
    async def run():
        f = await frames()
        return await asyncio.to_thread(core.pnl, f["facts"], f["ads"], start, end, period)
    return await cached(_k("pnl", start, end, period), run)


async def get_cashflow(start: date, end: date, platform: str = "all"):
    """platform="all" = mọi sàn đã kết nối; tên sàn = chỉ đơn/settlement của sàn đó (cùng công thức core.cashflow)."""
    g, tol = settings.overdue_grace_days, settings.mismatch_tolerance_pct

    async def run():
        f = await frames()
        o, st = f["orders"], f["settlements"]
        if platform != "all":
            o, st = only_platforms(o, (platform,)), only_platforms(st, (platform,))
        return await asyncio.to_thread(core.cashflow, o, st, _now(), TZ, start, end, g, tol)
    return await cached(_k("cashflow", platform, start, end, g, tol), run)


async def get_rfm(start: date, end: date):
    async def run():
        f = await frames()
        return await asyncio.to_thread(core.rfm, f["orders"], _now(), TZ, start, end)
    return await cached(_k("rfm", start, end), run)


async def get_forecast(horizon: int = 30, display_start: date | None = None):
    async def run():
        from app.analytics.forecast import forecast

        f = await frames()
        return await asyncio.to_thread(forecast, f["facts"], today(), horizon, display_start)
    return await cached(_k("forecast", horizon, display_start), run)


async def get_insights(start: date, end: date):
    lm, hr = settings.low_margin_pct / 100, settings.high_return_pct / 100

    async def run():
        f = await frames()
        products = await get_products(start, end)
        cash = await get_cashflow(*default_range(90))
        fc = await get_forecast(30)
        return await asyncio.to_thread(core.insights, f["facts"], products, cash, fc.get("summary"), today(), lm, hr)
    return await cached(_k("insights", start, end, lm, hr), run)


async def get_strategy(start: date, end: date):
    th = {**thresholds(), "target_net_margin_pct": settings.target_net_margin_pct, "low_margin_pct": settings.low_margin_pct}

    async def run():
        from app.analytics import strategy
        from app.analytics.health import health_check
        from app.db import SessionLocal as SL
        from app.models import TargetPlan

        f = await frames()
        products = await get_products(start, end)
        fc = await get_forecast(30)
        rfm = await get_rfm(today() - timedelta(days=364), today())
        cash = await get_cashflow(*default_range(90))
        async with SL() as s:
            plan = await s.get(TargetPlan, today().strftime("%Y-%m"))
        plan = plan.data if plan else None
        health = await asyncio.to_thread(health_check, f["facts"], plan, today(), f["ads"], th) if plan else None
        return await asyncio.to_thread(lambda: strategy.build(
            f=f["facts"], orders=f["orders"], ads=f["ads"], traffic=f["traffic"], snapshot=f["snapshot"], products=products,
            fc=fc, rfm=rfm, cash=cash, signals=f["signals"], plan=plan, health=health, start=start, end=end, today=today(), th=th))
    return await cached(_k("strategy", start, end, *th.values()), run)


async def get_sources():
    """What data feeds the recommendations, how fresh it is, and what is not obtainable."""
    from app.connectors import tiktok_ads
    from app.connectors.registry import source_of

    f = await frames()
    tr, sn, a, sig = f["traffic"], f["snapshot"], f["ads"], f["signals"]

    def rng(df, p):
        d = df.filter(pl.col("platform") == p)
        return {"rows": d.height, "from": d["day"].min() if d.height else None, "to": d["day"].max() if d.height else None}
    out = []
    for p in ("tiktok", "shopee", "lazada"):
        src = source_of(p)
        ad = a.filter(pl.col("platform") == p)
        out.append({"platform": p, "orders": src, "traffic": rng(tr, p), "products": sn.filter(pl.col("platform") == p).height,
                    "ads": {**rng(a, p), "sources": sorted(set(ad["source"].drop_nulls().to_list())),
                            "attributed_days": ad.filter(pl.col("attributed_gmv").is_not_null()).height}})
    return {"platforms": out, "tiktok_ads_api": tiktok_ads.enabled(),
            "signals": [{"key": k, "source": v["source"], "fetched_at": v["fetched_at"]} for k, v in sig.items() if not k.startswith("_")]}


def thresholds() -> dict:
    keys = ("max_cancel_pct", "min_net_margin_pct", "min_roas", "pace_good_pct", "pace_warn_pct", "high_return_pct")
    return {k: float(getattr(settings, k)) for k in keys}


async def get_health(plan: dict):
    th = thresholds()

    async def run():
        from app.analytics.health import health_check

        f = await frames()
        return await asyncio.to_thread(health_check, f["facts"], plan, today(), f["ads"], th)
    import hashlib, json as _json
    sig = hashlib.md5(_json.dumps([plan, th], sort_keys=True, default=str).encode()).hexdigest()[:10]
    return await cached(_k("health", plan["month"], sig), run)


async def warm_cache() -> None:
    """Precompute the heavy/default views right after each sync."""
    await get_forecast(30)
    s30, e = default_range(30)
    s90, _ = default_range(90)
    await asyncio.gather(get_overview(s30, e), get_products(s30, e), get_cashflow(s90, e), get_pnl(s90, e, "week"))
    await get_insights(s30, e)


async def get_wallet(platform: str, start: date, end: date):
    """Giao dịch ví sàn trong khoảng ngày (giờ địa phương) + giao dịch cuối trước đó để có số dư đầu kỳ.
    platform="all": gộp các sàn đã kết nối, không có số dư (mỗi sàn một ví, chỉ Shopee có số dư)."""
    from app.analytics.wallet import local_bounds, wallet_report
    from app.connectors.registry import source_of

    cols = ("platform, transaction_id, created_at, transaction_type, tab_type, money_flow, status, amount, balance_after, "
            "order_id, description")
    plats = list(connected_platforms()) if platform == "all" else [platform]

    async def run():
        a, b = local_bounds(start, end, TZ)
        async with SessionLocal() as s:
            rows = [dict(r._mapping) for r in (await s.execute(text(
                f"select {cols} from wallet_transactions where platform = any(:p) and created_at >= :a and created_at < :b"),
                {"p": plats, "a": a, "b": b})).all()]
            prev = None
            if platform != "all":
                prev = (await s.execute(text(
                    f"select {cols} from wallet_transactions where platform = :p and created_at < :a "
                    "order by created_at desc, transaction_id desc limit 1"), {"p": platform, "a": a})).first()
            span = (await s.execute(text("select min(created_at), max(created_at), count(*) from wallet_transactions "
                                         "where platform = any(:p)"), {"p": plats})).first()
        out = await asyncio.to_thread(wallet_report, rows, dict(prev._mapping) if prev else None, start, end, TZ,
                                      platform != "all")
        out["source"] = "live" if platform == "all" else source_of(platform)
        out["platforms"] = plats
        out["coverage"] = {"from": span[0], "to": span[1], "rows": span[2]}
        return out
    return await cached(_k("wallet", platform, *plats, start, end), run)


async def get_money(start: date, end: date, platform: str = "all"):
    """Dòng tiền tổng (ảnh chụp hiện tại) + lịch sử chốt theo ngày. Chỉ sàn đã kết nối (live); platform = 1 sàn hoặc all."""
    from app.analytics.money import money_overview, wallet_position

    plats = tuple(p for p in connected_platforms() if platform in ("all", p))

    async def run():
        now = _now()
        async with SessionLocal() as s:
            pending = [dict(r._mapping) for r in (await s.execute(text(
                "select platform, order_id, stage, amount, api_status, order_status, order_created_at, estimated "
                "from pending_funds where platform = any(:p)"), {"p": list(plats)})).all()]
            fetched = {r[0]: r[1] for r in (await s.execute(text(
                "select platform, max(fetched_at) from pending_funds group by 1"))).all()}
            wallet = [dict(r._mapping) for r in (await s.execute(text(
                "select platform, transaction_id, created_at, transaction_type, status, amount, balance_after, order_id "
                "from wallet_transactions where platform = any(:p) and created_at >= :a"),
                {"p": list(plats), "a": now - timedelta(days=60)})).all()]
            hist = [dict(r._mapping) for r in (await s.execute(text(
                "select day, platform, stage, amount from money_daily where platform = any(:p) and day between :a and :b order by day"),
                {"p": list(plats), "a": start, "b": end})).all()]
        positions = {p: wallet_position(p, [w for w in wallet if w["platform"] == p]) for p in plats}
        out = await asyncio.to_thread(money_overview, plats, positions, pending, fetched, now)
        days: dict = {}
        for h in hist:
            d = days.setdefault(h["day"].isoformat(), {"day": h["day"].isoformat()})
            d[h["platform"]] = d.get(h["platform"], 0) + h["amount"]
        out["history"] = list(days.values())
        out["platforms"] = list(plats)
        return out
    return await cached(_k("money", *plats, start, end), run)
