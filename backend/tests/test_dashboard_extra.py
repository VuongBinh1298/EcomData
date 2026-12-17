from datetime import date, datetime, timezone

import polars as pl

from app.analytics import core

TZ = "Asia/Ho_Chi_Minh"
ORDER_COLS = {"platform": pl.String, "order_id": pl.String, "status": pl.String, "buyer_id": pl.String,
              "created_at": pl.Datetime("us", "UTC"), "gross_amount": pl.Float64}
TRAFFIC_COLS = {"platform": pl.String, "day": pl.Date, "source": pl.String, "gmv": pl.Float64,
                "impressions": pl.Float64, "page_views": pl.Float64, "visitors": pl.Float64, "buyers": pl.Float64}
ADS_COLS = {"platform": pl.String, "day": pl.Date, "amount": pl.Float64, "attributed_gmv": pl.Float64,
            "gmvmax_cost": pl.Float64, "impressions": pl.Float64, "clicks": pl.Float64}


def _at(d: date, hour: int = 12) -> datetime:
    # 12:00 Hà Nội = 05:00 UTC, nên ngày địa phương trùng với ngày trong test
    return datetime(d.year, d.month, d.day, hour - 7, tzinfo=timezone.utc)


def _orders(rows):
    return pl.DataFrame([{"platform": "tiktok", "order_id": oid, "status": st, "buyer_id": b,
                          "created_at": _at(d), "gross_amount": 100.0} for oid, b, d, st in rows],
                        schema=ORDER_COLS)


def test_new_vs_returning_customers():
    # A mua trước kỳ (→ quay lại); B lần đầu trong kỳ (→ mới) mua 2 đơn; C huỷ đơn (không tính)
    orders = _orders([
        ("o1", "A", date(2026, 11, 20), "COMPLETED"),
        ("o2", "A", date(2026, 12, 1), "COMPLETED"),
        ("o3", "B", date(2026, 12, 1), "COMPLETED"),
        ("o4", "B", date(2026, 12, 2), "COMPLETED"),
        ("o5", "C", date(2026, 12, 2), "CANCELLED"),
        ("o6", "H", date(2026, 11, 1), "COMPLETED"),  # lịch sử trước kỳ so sánh → đủ để phân loại
    ])
    r = core.dashboard_extra(orders, None, None, date(2026, 12, 1), date(2026, 12, 2),
                             date(2026, 11, 29), date(2026, 11, 30), TZ, gmv=0.0, ads_total=0.0)
    c = r["customers"]
    assert c["buyers"] == 2 and c["new"] == 1 and c["returning"] == 1
    assert c["new_orders"] == 2 and c["returning_orders"] == 1
    types = {t["type"]: t for t in r["customer_types"]}
    assert types["Khách mới"]["share"] == 0.5
    assert r["cac"] is None  # không có chi tiêu ads


def test_short_history_hides_new_vs_returning():
    # lịch sử bắt đầu sau kỳ so sánh → không biết ai là khách mới thật, chỉ ẩn phân loại
    orders = _orders([("o1", "A", date(2026, 12, 1), "COMPLETED"), ("o2", "B", date(2026, 12, 1), "COMPLETED")])
    r = core.dashboard_extra(orders, None, None, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=1000.0, ads_total=400.0)
    assert r["customers"]["buyers"] == 2 and r["customers"]["new"] is None
    assert r["customer_types"] == [] and r["cac"] is None


def test_no_buyers_hides_customer_block():
    orders = _orders([("o1", "A", date(2026, 11, 1), "COMPLETED")])
    r = core.dashboard_extra(orders, None, None, date(2026, 12, 1), date(2026, 12, 2),
                             date(2026, 11, 29), date(2026, 11, 30), TZ, gmv=0.0, ads_total=0.0)
    assert r["customers"] is None and r["customer_types"] == []


def test_cac_and_acos_use_ads_total():
    orders = _orders([("o0", "Z", date(2026, 11, 1), "COMPLETED"), ("o1", "A", date(2026, 12, 1), "COMPLETED"),
                      ("o2", "B", date(2026, 12, 1), "COMPLETED")])
    r = core.dashboard_extra(orders, None, None, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=1000.0, ads_total=400.0)
    assert r["cac"] == 200.0  # 400 / 2 khách mới
    assert r["acos"] == 0.4   # 400 / 1000 GMV


def test_funnel_cvr_and_sources():
    traffic = pl.DataFrame([
        ("tiktok", date(2026, 12, 1), "LIVE", 500.0, 1000.0, 300.0, 200.0, 10.0),
        ("tiktok", date(2026, 12, 1), "VIDEO", 100.0, 4000.0, 900.0, 800.0, 20.0),
    ], schema=TRAFFIC_COLS, orient="row")
    r = core.dashboard_extra(_orders([]), traffic, None, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=0.0, ads_total=0.0)
    f = r["funnel"]
    assert f["visitors"] == 1000.0 and f["buyers"] == 30.0 and f["cvr"] == 0.03
    assert f["impressions"] == 5000.0
    assert [s["source"] for s in r["traffic_sources"]] == ["VIDEO", "LIVE"]
    assert r["traffic_sources"][0]["cvr"] == 0.025


def test_funnel_without_buyers_hides_cvr():
    traffic = pl.DataFrame([("tiktok", date(2026, 12, 1), "LIVE", 0.0, 1000.0, 300.0, 200.0, 0.0)],
                           schema=TRAFFIC_COLS, orient="row")
    r = core.dashboard_extra(_orders([]), traffic, None, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=0.0, ads_total=0.0)
    assert r["funnel"]["visitors"] == 200.0 and r["funnel"]["cvr"] is None and r["funnel"]["buyers"] is None
    assert r["traffic_sources"][0]["cvr"] is None


def test_partial_clicks_coverage_hides_ctr():
    # clicks có ở 1/2 ngày chi tiêu → không tính CTR/CPC
    ads = pl.DataFrame([
        ("tiktok", date(2026, 12, 1), 1000.0, 0.0, 0.0, 10000.0, 100.0),
        ("tiktok", date(2026, 12, 2), 1000.0, 0.0, 0.0, 10000.0, None),
    ], schema=ADS_COLS, orient="row")
    r = core.dashboard_extra(_orders([]), None, ads, date(2026, 12, 1), date(2026, 12, 2),
                             date(2026, 11, 29), date(2026, 11, 30), TZ, gmv=0.0, ads_total=2000.0)
    t = r["ads_channels"][0]
    assert t["clicks"] is None and t["ctr"] is None and t["cpc"] is None
    assert t["impressions"] == 20000.0 and t["cpm"] == 100.0


def test_no_traffic_hides_funnel():
    r = core.dashboard_extra(_orders([]), None, None, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=0.0, ads_total=0.0)
    assert r["funnel"] is None and r["traffic_sources"] == []


def test_ads_ctr_cpc_cpm_and_missing_clicks():
    ads = pl.DataFrame([
        ("tiktok", date(2026, 12, 1), 1000.0, 0.0, 0.0, 10000.0, 100.0),
        ("google", date(2026, 12, 1), 500.0, 0.0, 0.0, None, None),  # không có clicks/impressions
    ], schema=ADS_COLS, orient="row")
    r = core.dashboard_extra(_orders([]), None, ads, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=0.0, ads_total=1500.0)
    rows = {x["platform"]: x for x in r["ads_channels"]}
    t = rows["tiktok"]
    assert t["ctr"] == 0.01 and t["cpc"] == 10.0 and t["cpm"] == 100.0
    g = rows["google"]
    assert g["spend"] == 500.0 and g["ctr"] is None and g["cpc"] is None and g["cpm"] is None
    assert r["ads_last_day"] == date(2026, 12, 1)
    day = r["ads_daily"][0]
    assert day["tiktok"] == 1000.0 and day["google"] == 500.0 and day["total"] == 1500.0


def test_ads_growth_vs_previous_period():
    ads = pl.DataFrame([
        ("tiktok", date(2026, 11, 30), 200.0, 0.0, 0.0, None, None),
        ("tiktok", date(2026, 12, 1), 300.0, 0.0, 0.0, None, None),
    ], schema=ADS_COLS, orient="row")
    r = core.dashboard_extra(_orders([]), None, ads, date(2026, 12, 1), date(2026, 12, 1),
                             date(2026, 11, 30), date(2026, 11, 30), TZ, gmv=0.0, ads_total=300.0)
    assert r["ads_channels"][0]["spend_growth"] == 0.5
