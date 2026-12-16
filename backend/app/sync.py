from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, text, tuple_
from sqlalchemy.dialects.postgresql import insert

from app.cache import bump_version
from app.config import settings
from app.connectors.base import NormOrder, NormSettlement
from app.connectors.mock import CATALOG
from app.connectors.registry import build_connector, source_of
from app.db import SessionLocal
from app.models import (AdSpend, Credential, Order, OrderItem, ProductCost, ProductSnapshot, Settlement, SyncLog,
                        TrafficDaily, WalletTransaction, PendingFund, MoneyDaily)

log = logging.getLogger(__name__)
PLATFORMS = ("tiktok", "shopee", "lazada")
OVERLAP = timedelta(minutes=5)
_lock = asyncio.Lock()

FEE_COLS = ("commission_fee", "transaction_fee", "service_fee", "shipping_fee_seller", "escrow_amount")
ORDER_COLS = [c.name for c in Order.__table__.columns if c.name != "id"]


def _chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def _last_per_key(items, key):
    """A single INSERT ... ON CONFLICT cannot touch the same key twice; keep the last occurrence."""
    return list({key(x): x for x in items}.values())


async def _upsert_orders(session, orders: list[NormOrder]) -> None:
    orders = _last_per_key(orders, lambda o: (o.platform, o.order_id))
    rows = [{c: getattr(o, c) for c in ORDER_COLS} for o in orders]
    for chunk in _chunks(rows, 1000):
        stmt = insert(Order).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["platform", "order_id"],
            set_={c: stmt.excluded[c] for c in ORDER_COLS if c not in ("platform", "order_id")},
        )
        await session.execute(stmt)
    # replace line items of touched orders
    for chunk in _chunks(orders, 2000):
        keys = [(o.platform, o.order_id) for o in chunk]
        await session.execute(delete(OrderItem).where(tuple_(OrderItem.platform, OrderItem.order_id).in_(keys)))
        items = [
            {"platform": o.platform, "order_id": o.order_id, "line_no": it.line_no, "sku": it.sku,
             "product_name": it.product_name[:255], "quantity": it.quantity, "unit_price": it.unit_price}
            for o in chunk for it in o.items
        ]
        for ic in _chunks(items, 3000):
            await session.execute(insert(OrderItem).values(ic))


async def _upsert_settlements(session, rows: list[NormSettlement]) -> None:
    data = [s.__dict__ for s in _last_per_key(rows, lambda s: (s.platform, s.order_id))]
    for chunk in _chunks(data, 3000):
        stmt = insert(Settlement).values(chunk)
        stmt = stmt.on_conflict_do_update(
            index_elements=["platform", "order_id"],
            set_={"amount": stmt.excluded.amount, "settled_at": stmt.excluded.settled_at, "fees": stmt.excluded.fees},
        )
        await session.execute(stmt)


APPLY_FEES = text(f"""
    update orders o set {", ".join(f"{c} = (s.fees->>'{c}')::float8" for c in FEE_COLS)}
    from settlements s
    where s.platform = o.platform and s.order_id = o.order_id and (s.fees->>'escrow_amount') is not null
      and o.platform = :p and o.updated_at >= cast(:since as timestamptz) - interval '60 days'
""")


async def _seed_mock_costs(session) -> None:
    if await session.scalar(select(func.count()).select_from(ProductCost)):
        return
    await session.execute(insert(ProductCost).values(
        [{"sku": s, "name": n, "cost_price": c} for s, n, _p, c, _w, _t in CATALOG]
    ).on_conflict_do_nothing())


async def _live_token(session, platform: str, connector) -> None:
    """Refresh OAuth token when close to expiry and persist it."""
    cred = await session.get(Credential, platform)
    if cred is None:
        refresh = getattr(settings, f"{platform}_refresh_token", "")
        if not refresh:
            return
        cred = Credential(platform=platform, access_token=connector.token, refresh_token=refresh)
        session.add(cred)
    connector.token = cred.access_token or connector.token
    if (cred.extra or {}).get("shop_cipher") and hasattr(connector, "cipher"):
        connector.cipher = cred.extra["shop_cipher"]
    if (cred.extra or {}).get("shop_id") and hasattr(connector, "shop_id"):
        connector.shop_id = cred.extra["shop_id"]  # shop chọn lúc uỷ quyền OAuth thắng giá trị .env
    now = datetime.now(timezone.utc)
    if cred.refresh_token and (cred.expires_at is None or cred.expires_at - now < timedelta(minutes=30)):
        r = await connector.refresh(cred.refresh_token)
        cred.access_token, cred.refresh_token = r["access_token"], r["refresh_token"]
        if r.get("expires_at"):
            cred.expires_at = datetime.fromtimestamp(int(r["expires_at"]), timezone.utc)
        else:
            cred.expires_at = now + timedelta(seconds=int(r.get("expires_in", 3600)))
    await session.commit()


async def _sync_extras(session, platform: str, conn) -> str | None:
    """Traffic funnel, listing snapshot and ad performance. Failures here never fail the order sync."""
    errors = []
    today = datetime.now(settings.tz).date()
    have = await session.scalar(select(func.count()).select_from(TrafficDaily).where(TrafficDaily.platform == platform))
    start = today - timedelta(days=4 if have else min(settings.history_days, 120))
    # hôm nay cũng lấy: TikTok trả 0 cho đến khi công bố, lần sync sau sẽ tự cập nhật
    for name, job in (("traffic", conn.fetch_traffic(start, today)),
                      ("products", conn.fetch_products()), ("ads", conn.fetch_ads(start, today - timedelta(days=1)))):
        try:
            rows = await job
            if not rows:
                continue
            if name == "traffic":
                stmt = insert(TrafficDaily).values([{"platform": platform, **{k: r.get(k, 0) or 0 for k in TRAFFIC_COLS}, "day": r["day"], "source": r["source"]} for r in rows])
                stmt = stmt.on_conflict_do_update(index_elements=["platform", "day", "source"],
                                                  set_={k: getattr(stmt.excluded, k) for k in TRAFFIC_COLS})
            elif name == "products":
                now = datetime.now(timezone.utc)
                # one row per SKU: the same seller_sku can appear under several products in one page,
                # and PostgreSQL rejects ON CONFLICT when a single INSERT touches the same key twice.
                stmt = insert(ProductSnapshot).values([{"platform": platform, "sku": r["sku"], "name": r.get("name", ""),
                    "price": r.get("price"), "stock": r.get("stock"), "views_30d": r.get("views_30d"),
                    "rating": r.get("rating"), "updated_at": now} for r in dedupe_skus(rows)])
                stmt = stmt.on_conflict_do_update(index_elements=["platform", "sku"], set_={
                    k: getattr(stmt.excluded, k) for k in ("name", "price", "stock", "views_30d", "rating", "updated_at")})
            else:
                src = "mock" if conn.source == "mock" else "api"
                stmt = insert(AdSpend).values([{"platform": platform, "day": r["day"], "amount": r["amount"],
                    "attributed_gmv": r.get("attributed_gmv"), "impressions": r.get("impressions"),
                    "clicks": r.get("clicks"), "source": src} for r in rows])
                # never overwrite numbers a person typed in or imported
                stmt = stmt.on_conflict_do_update(index_elements=["day", "platform"], set_={
                    k: getattr(stmt.excluded, k) for k in ("amount", "attributed_gmv", "impressions", "clicks", "source")},
                    where=AdSpend.source.in_(("api", "mock")))
            for chunk_stmt in [stmt]:
                await session.execute(chunk_stmt)
            await session.commit()
        except Exception as e:
            await session.rollback()
            log.warning("enrichment %s/%s failed: %s", platform, name, e)
            errors.append(f"{name}: {type(e).__name__}: {e}")
    try:
        await _sync_wallet(session, platform, conn)
    except Exception as e:
        await session.rollback()
        log.warning("enrichment %s/wallet failed: %s", platform, e)
        errors.append(f"wallet: {type(e).__name__}: {e}")
    try:
        await _sync_pending(session, platform, conn)
    except Exception as e:
        await session.rollback()
        log.warning("enrichment %s/pending failed: %s", platform, e)
        errors.append(f"pending: {type(e).__name__}: {e}")
    return "; ".join(errors) or None


WALLET_COLS = ("created_at", "transaction_type", "tab_type", "money_flow", "status", "amount", "balance_after",
               "order_id", "description")


async def _sync_wallet(session, platform: str, conn) -> int:
    """All wallet transactions (money in/out, withdrawals). Backfills history_days on first run."""
    now = datetime.now(timezone.utc)
    last = await session.scalar(select(func.max(WalletTransaction.created_at)).where(WalletTransaction.platform == platform))
    since = last - timedelta(days=conn.wallet_overlap_days) if last else now - timedelta(days=settings.history_days)
    rows = _last_per_key(await conn.fetch_wallet(since, now), lambda r: r["transaction_id"])
    for chunk in _chunks(rows, 2000):
        stmt = insert(WalletTransaction).values([{"platform": platform, **r} for r in chunk])
        stmt = stmt.on_conflict_do_update(index_elements=["platform", "transaction_id"],
                                          set_={c: getattr(stmt.excluded, c) for c in WALLET_COLS})
        await session.execute(stmt)
    await session.commit()
    return len(rows)


PENDING_LOOKBACK = timedelta(days=90)
# Lazada: trạng thái kết thúc, tiền không còn về (hàng đã hoàn về shop, huỷ, thất lạc đã xử lý)
LAZADA_TERMINAL = ("shipped_back_success", "returned", "canceled", "package_scrapped")
Q_ORDERS_PENDING = text("""
    select o.order_id, o.status, o.raw_status, o.escrow_amount, o.created_at from orders o
    where o.platform = :p and o.created_at >= :since and o.status not in ('CANCELLED', 'UNPAID')
      and not (o.raw_status = any(:terminal))
      and not exists (select 1 from settlements s where s.platform = o.platform and s.order_id = o.order_id)
""")


async def _sync_pending(session, platform: str, conn) -> int:
    """Ảnh chụp tiền chưa về ví (pending_funds) + chốt tổng theo giai đoạn hôm nay (money_daily)."""
    from app.analytics.money import stage_of, wallet_position

    now = datetime.now(timezone.utc)
    if conn.pending_source == "api":
        raw = await conn.fetch_pending()
        ids = list({r["order_id"] for r in raw if r["order_id"]})
        info = {r.order_id: r for r in (await session.execute(
            select(Order.order_id, Order.status, Order.raw_status, Order.created_at)
            .where(Order.platform == platform, Order.order_id.in_(ids)))).all()} if ids else {}
        rows = []
        for r in raw:
            o = info.get(r["order_id"])
            rows.append({"ref_id": r["ref_id"], "order_id": r["order_id"], "amount": r["amount"], "api_status": r["api_status"][:128],
                         "order_status": o.raw_status if o else "", "order_created_at": o.created_at if o else None,
                         "stage": stage_of(r["api_status"], o.status if o else "", o.raw_status if o else ""), "estimated": False})
    else:  # sàn không có API tiền chờ: ước tính từ đơn chưa có giao dịch tài chính nào
        res = await session.execute(Q_ORDERS_PENDING, {"p": platform, "since": now - PENDING_LOOKBACK,
                                                       "terminal": list(LAZADA_TERMINAL)})
        rows = [{"ref_id": o.order_id, "order_id": o.order_id, "amount": o.escrow_amount, "api_status": "",
                 "order_status": o.raw_status, "order_created_at": o.created_at,
                 "stage": stage_of("", o.status, o.raw_status), "estimated": True} for o in res.all()]
    await session.execute(delete(PendingFund).where(PendingFund.platform == platform))
    for chunk in _chunks(rows, 2000):
        await session.execute(insert(PendingFund).values([{"platform": platform, "fetched_at": now, **r} for r in chunk]))

    wallet = [dict(r._mapping) for r in (await session.execute(
        select(WalletTransaction.transaction_id, WalletTransaction.created_at, WalletTransaction.transaction_type,
               WalletTransaction.status, WalletTransaction.amount, WalletTransaction.balance_after, WalletTransaction.order_id)
        .where(WalletTransaction.platform == platform, WalletTransaction.created_at >= now - timedelta(days=60)))).all()]
    totals: dict[str, list] = {}
    for x in wallet_position(platform, wallet) + [{"stage": r["stage"], "amount": r["amount"], "items": 1} for r in rows]:
        t = totals.setdefault(x["stage"], [0.0, 0])
        t[0] += x["amount"]
        t[1] += x["items"]
    day = now.astimezone(settings.tz).date()
    await session.execute(delete(MoneyDaily).where(MoneyDaily.day == day, MoneyDaily.platform == platform))
    if totals:
        await session.execute(insert(MoneyDaily).values([{"day": day, "platform": platform, "stage": k, "amount": round(v[0]),
                                                           "items": v[1]} for k, v in totals.items()]))
    await session.commit()
    return len(rows)


TRAFFIC_COLS = ("gmv", "impressions", "page_views", "visitors", "buyers")


def dedupe_skus(rows: list[dict]) -> list[dict]:
    """Keep the last row per non-empty SKU (a product list may repeat a SKU)."""
    return list({r["sku"]: r for r in rows if r.get("sku")}.values())


async def sync_platform(platform: str, since: datetime | None = None) -> SyncLog | None:
    """Sync one platform. `since` forces the window start (backfill); otherwise the watermark is used."""
    conn = build_connector(platform)
    if conn is None:
        return None
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        if since is None:
            # Watermark only from runs against the same kind of source that happened after the live
            # authorization: earlier sandbox/mock runs labelled "live" must not hide real history.
            cutoff = None
            if conn.source == "live":
                cred = await session.get(Credential, platform)
                auth_at = (cred.extra or {}).get("authorized_at") if cred else None
                cutoff = datetime.fromisoformat(auth_at) if auth_at else None
            q = select(SyncLog.window_to).where(SyncLog.platform == platform, SyncLog.status == "ok",
                                                SyncLog.source == conn.source)
            if cutoff is not None:
                q = q.where(SyncLog.started_at >= cutoff)
            last = await session.scalar(q.order_by(SyncLog.id.desc()).limit(1))
            since = (last - OVERLAP) if last else now - timedelta(days=settings.history_days)
        entry = SyncLog(platform=platform, source=conn.source, started_at=now, window_from=since, window_to=now)
        session.add(entry)
        await session.commit()
        try:
            if conn.source == "live":
                await _live_token(session, platform, conn)
            else:
                await _seed_mock_costs(session)
            orders = await conn.fetch_orders(since, now)
            settlements = await conn.fetch_settlements(since, now)
            await _upsert_orders(session, orders)
            await _upsert_settlements(session, settlements)
            # actual fees from finance data win over estimates in order payloads
            await session.execute(APPLY_FEES, {"p": platform, "since": since})
            entry.orders_upserted, entry.settlements_upserted = len(orders), len(settlements)
            entry.status = "ok"
            await session.commit()
            extra_err = await _sync_extras(session, platform, conn)
            if extra_err:
                entry.error = f"enrichment: {extra_err}"[:2000]
        except Exception as e:  # keep the scheduler alive; error is visible in sync log
            await session.rollback()
            log.exception("sync %s failed", platform)
            await session.refresh(entry)
            entry.status, entry.error = "error", f"{type(e).__name__}: {e}"[:2000]
        finally:
            if conn.source == "live":
                await conn.aclose()
        entry.finished_at = datetime.now(timezone.utc)
        await session.commit()
        log.info("sync %s %s: %s orders, %s settlements", platform, entry.status,
                 entry.orders_upserted, entry.settlements_upserted)
        return entry


async def run_pipeline() -> dict:
    """Sync all platforms then refresh precomputed analytics. Never runs twice concurrently."""
    if _lock.locked():
        return {"skipped": "already running"}
    async with _lock:
        results = await asyncio.gather(*(sync_platform(p) for p in PLATFORMS if source_of(p) != "off"))
        from app.connectors import tiktok_ads

        try:
            await tiktok_ads.sync()
        except Exception:
            log.exception("tiktok ads sync failed")
        await bump_version()
        from app.analytics.service import warm_cache

        await warm_cache()
        from app.analytics import ads_watch

        try:
            await ads_watch.run_checks()
        except Exception:
            log.exception("ads watch failed")
        return {r.platform: {"status": r.status, "orders": r.orders_upserted} for r in results if r}
