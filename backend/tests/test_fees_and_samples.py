from datetime import date, datetime, timezone

import polars as pl

from app.analytics import core
from app.connectors.tiktok import TikTokConnector
from tests.conftest import TZ


def test_sample_shipping_not_double_counted():
    row = {"fee_amount": "-34000", "shipping_cost_amount": "-34000", "gross_sales_amount": "0",
           "platform_commission_amount": "0", "transaction_fee_amount": None}
    fees = TikTokConnector._fees(row)
    assert fees["shipping_fee_seller"] == 34000.0
    assert fees["service_fee"] == 0.0


def test_order_fee_unchanged_when_sale_exists():
    row = {"fee_amount": "-12806", "shipping_cost_amount": "0", "gross_sales_amount": "60000",
           "platform_commission_amount": "-4623", "settlement_amount": "24194"}
    fees = TikTokConnector._fees(row)
    assert fees["commission_fee"] == 4623.0
    assert fees["service_fee"] == 8183.0


def test_sample_order_cost_is_fees_plus_cogs():
    ts = datetime(2026, 12, 6, 3, tzinfo=timezone.utc)
    o = pl.DataFrame([{"platform": "tiktok", "order_id": "s", "status": "COMPLETED", "buyer_id": "b",
                       "created_at": ts, "delivered_at": None, "gross_amount": 0.0, "seller_discount": 0.0,
                       "commission_fee": 0.0, "transaction_fee": 0.0, "service_fee": 0.0,
                       "shipping_fee_seller": 30.0, "escrow_amount": -30.0}],
                     schema_overrides={"created_at": pl.Datetime("us", "UTC")})
    it = pl.DataFrame([{"platform": "tiktok", "order_id": "s", "sku": "X", "product_name": "x",
                        "quantity": 1, "unit_price": 0.0}])
    costs = pl.DataFrame({"sku": ["X"], "cost_price": [50.0]})
    st = pl.DataFrame(schema={"platform": pl.String, "order_id": pl.String, "amount": pl.Float64,
                              "settled_at": pl.Datetime("us", "UTC")})
    f = core.fact_lines(o, it, st, costs, TZ, None)
    ov = core.overview(f, date(2026, 12, 6), date(2026, 12, 6), None, None)["kpis"]
    assert ov["sample_cost"] == 80.0  # 30 ship + 50 giá cost
    assert ov["profit"] == -80.0
