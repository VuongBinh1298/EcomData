import asyncio
from datetime import datetime, timedelta, timezone

import polars as pl
import pytest

from app.connectors.mock import CATALOG, MockConnector

NOW = datetime(2026, 12, 9, 3, 0, tzinfo=timezone.utc)
TZ = "Asia/Ho_Chi_Minh"
ORDER_SCHEMA = {
    "platform": pl.String, "order_id": pl.String, "status": pl.String, "buyer_id": pl.String,
    "created_at": pl.Datetime("us", "UTC"), "delivered_at": pl.Datetime("us", "UTC"),
    "gross_amount": pl.Float64, "seller_discount": pl.Float64, "commission_fee": pl.Float64,
    "transaction_fee": pl.Float64, "service_fee": pl.Float64, "shipping_fee_seller": pl.Float64,
    "escrow_amount": pl.Float64,
}


def mock_frames(days=150):
    orders, items, setts = [], [], []
    for p in ("tiktok", "shopee", "lazada"):
        c = MockConnector(p)
        os_ = asyncio.run(c.fetch_orders(NOW - timedelta(days=days), NOW))
        ss = asyncio.run(c.fetch_settlements(NOW - timedelta(days=days), NOW))
        for o in os_:
            orders.append({k: getattr(o, k) for k in ORDER_SCHEMA})
            items += [{"platform": p, "order_id": o.order_id, "sku": i.sku, "product_name": i.product_name,
                       "quantity": i.quantity, "unit_price": float(i.unit_price)} for i in o.items]
        setts += [s.__dict__ for s in ss]
    o = pl.DataFrame(orders, schema=ORDER_SCHEMA)
    i = pl.DataFrame(items)
    s = pl.DataFrame(setts, schema={"platform": pl.String, "order_id": pl.String, "amount": pl.Float64,
                                    "settled_at": pl.Datetime("us", "UTC")})
    costs = pl.DataFrame([{"sku": s_, "cost_price": float(c)} for s_, _n, _p, c, _w, _t in CATALOG])
    return o, i, s, costs


@pytest.fixture(scope="session")
def frames():
    return mock_frames()
