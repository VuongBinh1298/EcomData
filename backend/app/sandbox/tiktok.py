"""Local TikTok Shop Open API (202309) simulator for demos without real credentials.

Serves the same JSON shapes the real API returns, validates the HMAC signature and
access token, and paginates — so the real TikTokConnector (signing, paging, parsing)
is exercised end-to-end. Data comes from the deterministic MockConnector.
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.config import settings
from app.connectors.mock import MockConnector
from app.connectors.tiktok import sign

PREFIX = "/sandbox/tiktok"
router = APIRouter(prefix=PREFIX, include_in_schema=False)
_gen = MockConnector("tiktok")

RAW = {"TO_SHIP": "AWAITING_SHIPMENT", "SHIPPING": "IN_TRANSIT", "DELIVERED": "DELIVERED",
       "COMPLETED": "COMPLETED", "CANCELLED": "CANCELLED", "RETURNED": "CANCELLED"}


def _err(code: int, msg: str, status: int = 200):
    return JSONResponse({"code": code, "message": msg, "data": None, "request_id": "sandbox"}, status_code=status)


async def _check(request: Request, body: bytes = b"") -> JSONResponse | None:
    q = dict(request.query_params)
    if request.headers.get("x-tts-access-token") != settings.tiktok_access_token:
        return _err(105002, "Invalid access token", 401)
    path = request.url.path.removeprefix(PREFIX)
    expected = sign(settings.tiktok_app_secret, path, q, body.decode())
    if q.get("sign") != expected:
        return _err(106001, "Invalid signature")
    if q.get("app_key") != settings.tiktok_app_key:
        return _err(106011, "Invalid app_key")
    return None


def _ok(data: dict):
    return {"code": 0, "message": "Success", "data": data, "request_id": "sandbox"}


def _page(items: list, request: Request, key: str) -> dict:
    size = min(int(request.query_params.get("page_size", 20)), 100)
    start = int(request.query_params.get("page_token") or 0)
    nxt = start + size
    return {key: items[start:nxt], "next_page_token": str(nxt) if nxt < len(items) else "", "total_count": len(items)}


def _ts(dt: datetime | None) -> int | None:
    return int(dt.timestamp()) if dt else None


@router.post("/order/202309/orders/search")
async def orders_search(request: Request):
    body = await request.body()
    if err := await _check(request, body):
        return err
    f = json.loads(body or b"{}")
    since = datetime.fromtimestamp(f.get("update_time_ge", 0), timezone.utc)
    until = datetime.fromtimestamp(f.get("update_time_lt", 2_000_000_000), timezone.utc)
    until = min(until, datetime.now(timezone.utc))
    orders = [o for o in (await _snapshot())["orders"] if since <= o.updated_at < until]
    out = []
    for o in orders:
        lines = [{"id": f"{o.order_id}-{it.line_no}-{u}", "sku_id": it.sku, "seller_sku": it.sku,
                  "product_name": it.product_name, "original_price": str(int(it.unit_price)),
                  "sale_price": str(int(it.unit_price)), "currency": "VND"}
                 for it in o.items for u in range(it.quantity)]  # TikTok: one line item per unit
        out.append({
            "id": o.order_id, "status": RAW[o.status], "user_id": o.buyer_id,
            "create_time": _ts(o.created_at), "update_time": _ts(o.updated_at),
            "delivery_time": _ts(o.delivered_at),
            "cancel_reason": "Return/Refund" if o.status == "RETURNED" else ("Buyer cancelled" if o.status == "CANCELLED" else ""),
            "payment": {
                "currency": "VND",
                "original_total_product_price": str(int(o.gross_amount)),
                "seller_discount": str(int(o.seller_discount)),
                "platform_discount": str(int(o.platform_discount)),
                "sub_total": str(int(o.gross_amount - o.seller_discount - o.platform_discount)),
                "total_amount": str(int(o.gross_amount - o.seller_discount - o.platform_discount)),
            },
            "line_items": lines,
        })
    return _ok(_page(out, request, "orders"))


_snap: dict = {"at": None}


async def _snapshot():
    """All generated orders/settlements, regenerated at most once a minute (sandbox speed-up)."""
    now = datetime.now(timezone.utc)
    if _snap["at"] is None or now - _snap["at"] > timedelta(seconds=60):
        start = now - timedelta(days=settings.history_days + 40)
        _snap.update(at=now, orders=sorted(await _gen.fetch_orders(start, now), key=lambda o: o.updated_at),
                     settlements=await _gen.fetch_settlements(start, now))
    return _snap


async def _settlements_by_day(since: datetime, until: datetime):
    snap = await _snapshot()
    orders = {o.order_id: o for o in snap["orders"]}
    by_day: dict[str, list] = defaultdict(list)
    for s in (x for x in snap["settlements"] if since <= x.settled_at < until):
        day = s.settled_at.astimezone(settings.tz).date().isoformat()
        by_day[day].append((s, orders.get(s.order_id)))
    return by_day


@router.get("/finance/202309/statements")
async def statements(request: Request):
    if err := await _check(request):
        return err
    q = request.query_params
    since = datetime.fromtimestamp(int(q.get("statement_time_ge", 0)), timezone.utc)
    until = min(datetime.fromtimestamp(int(q.get("statement_time_lt", 2_000_000_000)), timezone.utc),
                datetime.now(timezone.utc))
    by_day = await _settlements_by_day(since, until)
    sts = [{"id": f"ST{day.replace('-', '')}", "statement_time": _ts(max(s.settled_at for s, _ in rows)),
            "settlement_amount": str(int(sum(s.amount for s, _ in rows))), "currency": "VND",
            "payment_status": "PAID"} for day, rows in sorted(by_day.items())]
    return _ok(_page(sts, request, "statements"))


@router.get("/finance/202309/statements/{statement_id}/statement_transactions")
async def statement_transactions(statement_id: str, request: Request):
    if err := await _check(request):
        return err
    d = datetime.strptime(statement_id[2:], "%Y%m%d").replace(tzinfo=settings.tz)
    by_day = await _settlements_by_day(d.astimezone(timezone.utc), (d + timedelta(days=1)).astimezone(timezone.utc))
    tx = []
    for s, o in by_day.get(d.date().isoformat(), []):
        if o is None:
            continue
        fee = o.commission_fee + o.transaction_fee + o.service_fee
        is_return = o.status == "RETURNED"
        tx.append({
            "id": f"TX{s.order_id}", "order_id": s.order_id, "type": "ORDER",
            "revenue_amount": "0" if is_return else str(int(o.gross_amount - o.seller_discount)),
            "fee_amount": "0" if is_return else str(-int(fee)),
            "shipping_cost_amount": str(int(s.amount)) if is_return else str(-int(o.shipping_fee_seller)),
            "settlement_amount": str(int(s.amount)),
            "fee_breakdown": {} if is_return else {
                "platform_commission_amount": str(-int(o.commission_fee)),
                "transaction_fee_amount": str(-int(o.transaction_fee)),
                "service_fee_amount": str(-int(o.service_fee)),
            },
        })
    return _ok(_page(tx, request, "statement_transactions"))


# ---- Analytics API: shop performance by content type (LIVE / VIDEO / PRODUCT_CARD) ----
@router.get("/analytics/202405/shop/performance")
async def shop_performance(request: Request):
    if err := await _check(request):
        return err
    q = request.query_params
    start = date.fromisoformat(q["start_date_ge"])
    end = date.fromisoformat(q["end_date_lt"]) - timedelta(days=1)
    end = min(end, datetime.now(settings.tz).date() - timedelta(days=1))  # data ready up to yesterday
    rows = await _gen.fetch_traffic(start, end) if end >= start else []
    by_day: dict = defaultdict(list)
    for r in rows:
        by_day[r["day"]].append(r)

    def bd(rs, k, money=False):
        return [{"type": r["source"], "amount": str(r[k]) if money else r[k], **({"currency": "VND"} if money else {})} for r in rs]

    intervals = [{
        "start_date": d.isoformat(), "end_date": (d + timedelta(days=1)).isoformat(),
        "gmv": {"amount": str(sum(r["gmv"] for r in rs)), "currency": "VND"},
        "gmv_breakdowns": bd(rs, "gmv", True), "product_impression_breakdowns": bd(rs, "impressions"),
        "product_page_view_breakdowns": bd(rs, "page_views"), "avg_product_page_visitor_breakdowns": bd(rs, "visitors"),
        "buyer_breakdowns": bd(rs, "buyers"),
    } for d, rs in sorted(by_day.items())]
    return _ok({"latest_available_date": end.isoformat(), "performance": {"intervals": intervals}})


@router.post("/product/202502/products/search")
async def products_search(request: Request):
    body = await request.body()
    if err := await _check(request, body):
        return err
    prods = [{"id": f"17{n:08d}", "title": p["name"], "status": "ACTIVATE", "skus": [{
        "id": f"SK{n:06d}", "seller_sku": p["sku"], "price": {"sale_price": str(p["price"]), "currency": "VND"},
        "inventory": [{"quantity": p["stock"], "warehouse_id": "WH1"}]}]}
        for n, p in enumerate(await _gen.fetch_products())]
    return _ok(_page(prods, request, "products"))
