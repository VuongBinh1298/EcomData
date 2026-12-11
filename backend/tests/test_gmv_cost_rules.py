from datetime import date, datetime, timezone

import polars as pl

from app.analytics import core
from tests.conftest import TZ


def _orders(created: datetime, status="DELIVERED"):
    return pl.DataFrame([{"platform": "tiktok", "order_id": "1", "status": status, "buyer_id": "b",
                          "created_at": created, "delivered_at": None, "gross_amount": 100.0,
                          "seller_discount": 0.0, "commission_fee": 0.0, "transaction_fee": 0.0,
                          "service_fee": 0.0, "shipping_fee_seller": 0.0, "escrow_amount": 0.0}],
                        schema_overrides={"created_at": pl.Datetime("us", "UTC")})


def _items(sku):
    return pl.DataFrame([{"platform": "tiktok", "order_id": "1", "sku": sku, "product_name": "x",
                          "quantity": 1, "unit_price": 100.0}])


EMPTY_SETTLE = pl.DataFrame(schema={"platform": pl.String, "order_id": pl.String, "amount": pl.Float64, "settled_at": pl.Datetime("us", "UTC")})
COSTS = pl.DataFrame({"sku": ["893531206817"], "cost_price": [40.0]})
ALIAS = pl.DataFrame({"alias_sku": ["TDSKTZI500"], "sku": ["893531206817"]})


def _cogs(created, sku, aliases=ALIAS):
    f = core.fact_lines(_orders(created), _items(sku), EMPTY_SETTLE, COSTS, TZ, aliases)
    return f["cogs"].sum()


def test_december_order_matches_barcode_only():
    dec = datetime(2026, 12, 5, 3, tzinfo=timezone.utc)
    assert _cogs(dec, "893531206817") == 40.0
    assert _cogs(dec, "TDSKTZI500") == 0.0  # mã cũ không được dùng sau tháng 12


def test_pre_december_order_uses_alias_to_barcode():
    nov = datetime(2026, 11, 20, 3, tzinfo=timezone.utc)
    assert _cogs(nov, "TDSKTZI500") == 40.0
    assert _cogs(nov, "893531206817") == 40.0  # barcode vẫn khớp trước tháng 12


def test_shop_gmv_overrides_headline_and_roas():
    f = core.fact_lines(_orders(datetime(2026, 12, 8, 3, tzinfo=timezone.utc)), _items("893531206817"),
                        EMPTY_SETTLE, COSTS, TZ, ALIAS)
    traffic = pl.DataFrame({"platform": ["tiktok", "tiktok"], "day": [date(2026, 12, 8)] * 2,
                            "source": ["LIVE", "VIDEO"], "gmv": [300.0, 700.0]})
    ads = pl.DataFrame({"day": [date(2026, 12, 8)], "platform": ["tiktok"], "amount": [500.0],
                        "attributed_gmv": [0.0], "source": ["import"]})
    ov = core.overview(f, date(2026, 12, 8), date(2026, 12, 8), ads, traffic)
    assert ov["kpis"]["gmv"] == 1000.0          # Shop Performance, không phải tổng đơn (100)
    assert ov["kpis"]["roas"] == 2.0            # 1000 / 500
    assert ov["daily"][0]["tiktok"] == 1000.0   # biểu đồ cùng nguồn với KPI


def test_overview_without_traffic_falls_back_to_orders():
    f = core.fact_lines(_orders(datetime(2026, 12, 8, 3, tzinfo=timezone.utc)), _items("893531206817"),
                        EMPTY_SETTLE, COSTS, TZ, ALIAS)
    ov = core.overview(f, date(2026, 12, 8), date(2026, 12, 8), None, None)
    assert ov["kpis"]["gmv"] == 100.0


def test_fallback_excludes_cancelled_and_returned_and_is_labelled():
    cancelled = core.fact_lines(_orders(datetime(2026, 12, 9, 3, tzinfo=timezone.utc), "CANCELLED"), _items("893531206817"),
                                EMPTY_SETTLE, COSTS, TZ, ALIAS)
    returned = core.fact_lines(_orders(datetime(2026, 12, 9, 3, tzinfo=timezone.utc), "RETURNED"), _items("893531206817"),
                               EMPTY_SETTLE, COSTS, TZ, ALIAS)
    d = date(2026, 12, 9)
    assert core.overview(cancelled, d, d, None, None)["kpis"]["gmv"] == 0
    ov = core.overview(returned, d, d, None, None)
    assert ov["kpis"]["gmv"] == 0 and ov["kpis"]["gmv_source"] == "orders"


def test_mixed_days_use_shop_where_published_and_orders_elsewhere():
    f = core.fact_lines(_orders(datetime(2026, 12, 9, 3, tzinfo=timezone.utc)), _items("893531206817"),
                        EMPTY_SETTLE, COSTS, TZ, ALIAS)
    traffic = pl.DataFrame({"platform": ["tiktok"], "day": [date(2026, 12, 8)], "source": ["VIDEO"], "gmv": [500.0]})
    ov = core.overview(f, date(2026, 12, 8), date(2026, 12, 9), None, traffic)
    assert ov["kpis"]["gmv"] == 600.0               # 500 (12-08, Shop Performance) + 100 (12-09, theo đơn)
    assert ov["kpis"]["gmv_source"] == "mixed"
    assert [r["tiktok"] for r in ov["daily"]] == [500.0, 100.0]


def test_fallback_gmv_is_buyer_paid_amount_including_buyer_shipping():
    o = _orders(datetime(2026, 12, 10, 3, tzinfo=timezone.utc)).with_columns(
        pl.lit(20.0).alias("seller_discount"), pl.lit(10.0).alias("platform_discount"),
        pl.lit(5.0).alias("buyer_shipping_fee"))
    f = core.fact_lines(o, _items("893531206817"), EMPTY_SETTLE, COSTS, TZ, ALIAS)
    ov = core.overview(f, date(2026, 12, 10), date(2026, 12, 10), None, None)
    # 100 - 20 (người bán giảm) - 10 (sàn giảm) + 5 (người mua trả phí ship) = 75, giống sub_total + ship trên TikTok
    assert ov["kpis"]["gmv"] == 75.0


def test_roas_total_vs_gmvmax():
    f = core.fact_lines(_orders(datetime(2026, 12, 8, 3, tzinfo=timezone.utc)), _items("893531206817"),
                        EMPTY_SETTLE, COSTS, TZ, ALIAS)
    ads = pl.DataFrame({"day": [date(2026, 12, 8), date(2026, 12, 8)], "platform": ["tiktok", "tiktok"],
                        "amount": [1000.0, 400.0], "attributed_gmv": [3000.0, 0.0],
                        "source": ["import", "import"], "gmvmax_cost": [600.0, None]})
    ov = core.overview(f, date(2026, 12, 8), date(2026, 12, 8), ads, None)["kpis"]
    # ROAS tổng: GMV (100 đơn) / tổng ads 1400; ROAS GMV Max: 3000 / 600
    assert ov["roas"] == round(100 / 1400, 2)
    assert ov["roas_gmvmax"] == 5.0 and ov["gmvmax_ads"] == 600.0


def test_roas_daily_table():
    f = core.fact_lines(_orders(datetime(2026, 12, 8, 3, tzinfo=timezone.utc)), _items("893531206817"),
                        EMPTY_SETTLE, COSTS, TZ, ALIAS)
    ads = pl.DataFrame({"day": [date(2026, 12, 8), date(2026, 12, 9)], "platform": ["tiktok", "tiktok"],
                        "amount": [1000.0, 500.0], "attributed_gmv": [3000.0, 0.0],
                        "source": ["import", "import"], "gmvmax_cost": [600.0, 0.0]})
    rows = core.overview(f, date(2026, 12, 8), date(2026, 12, 9), ads, None)["roas_daily"]
    assert [r["day"] for r in rows] == [date(2026, 12, 8), date(2026, 12, 9)]
    assert rows[0]["roas"] == 0.1 and rows[0]["roas_gmvmax"] == 5.0 and rows[0]["gmvmax_ads"] == 600.0
    assert rows[1]["gmv"] == 0.0 and rows[1]["roas"] == 0.0 and rows[1]["roas_gmvmax"] is None


def test_unsettled_order_fee_estimated_from_settled_rate():
    ts = datetime(2026, 12, 6, 3, tzinfo=timezone.utc)
    o = pl.DataFrame([
        {"platform": "tiktok", "order_id": "1", "status": "COMPLETED", "buyer_id": "b", "created_at": ts,
         "delivered_at": None, "gross_amount": 100.0, "seller_discount": 0.0, "commission_fee": 10.0,
         "transaction_fee": 0.0, "service_fee": 0.0, "shipping_fee_seller": 0.0, "escrow_amount": 90.0},
        {"platform": "tiktok", "order_id": "2", "status": "TO_SHIP", "buyer_id": "b", "created_at": ts,
         "delivered_at": None, "gross_amount": 200.0, "seller_discount": 0.0, "commission_fee": 0.0,
         "transaction_fee": 0.0, "service_fee": 0.0, "shipping_fee_seller": 0.0, "escrow_amount": 0.0}],
        schema_overrides={"created_at": pl.Datetime("us", "UTC")})
    it = pl.DataFrame([{"platform": "tiktok", "order_id": oid, "sku": "X", "product_name": "x", "quantity": 1,
                        "unit_price": p} for oid, p in [("1", 100.0), ("2", 200.0)]])
    st = pl.DataFrame({"platform": ["tiktok"], "order_id": ["1"], "amount": [90.0],
                       "settled_at": [ts]}, schema_overrides={"settled_at": pl.Datetime("us", "UTC")})
    f = core.fact_lines(o, it, st, COSTS.head(0).with_columns(pl.col("sku").cast(pl.String)), TZ, None)
    # tỷ lệ hoa hồng từ đơn đã quyết toán = 10 / 100 = 10%; đơn 2 chưa quyết toán ước tính 10% × 200 = 20
    assert f.filter(pl.col("order_id") == "1")["commission"].sum() == 10.0
    assert f.filter(pl.col("order_id") == "2")["commission"].sum() == 20.0
    assert f["provisional_fee"].sum() == 20.0


def test_combo_cost_is_units_times_barcode_cost():
    ts = datetime(2026, 12, 9, 3, tzinfo=timezone.utc)
    f = core.fact_lines(_orders(ts), _items("CB-893531206817-3"), EMPTY_SETTLE, COSTS, TZ, ALIAS)
    assert f["cogs"].sum() == 120.0  # 3 × 40


def test_old_combo_code_units_times_alias_cost():
    nov = datetime(2026, 11, 20, 3, tzinfo=timezone.utc)
    assert _cogs(nov, "2TDSKTZI500") == 80.0  # 2 × 40 (TDSKTZI500 → barcode 893531206817)
    assert _cogs(nov, "2XYZ999") == 0.0  # không có alias thì không tách số lượng
