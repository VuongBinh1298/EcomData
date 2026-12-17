from datetime import date

import polars as pl

from app.analytics import core
from tests.conftest import NOW, TZ

TODAY = date(2026, 12, 9)
START30 = date(2026, 11, 10)
START90 = date(2026, 9, 11)


def test_mock_has_all_statuses(frames):
    o, *_ = frames
    assert set(o["status"].unique()) >= {"TO_SHIP", "SHIPPING", "DELIVERED", "COMPLETED", "CANCELLED", "RETURNED"}
    assert o["order_id"].n_unique() == o.height


def test_fact_profit_identity(frames):
    f = core.fact_lines(*frames, tz=TZ)
    s = f.select(pl.col("net_revenue", "commission", "transaction", "service", "shipping", "cogs",
                        "return_loss", "profit").sum()).row(0, named=True)
    expected = s["net_revenue"] - s["commission"] - s["transaction"] - s["service"] - s["shipping"] - s["cogs"] - s["return_loss"]
    assert abs(expected - s["profit"]) < 1
    # cancelled lines produce no revenue
    assert f.filter(pl.col("is_cancelled"))["net_revenue"].sum() == 0


def test_overview_and_products(frames):
    f = core.fact_lines(*frames, tz=TZ)
    ov = core.overview(f, START30, TODAY)
    assert ov["kpis"]["gmv"] > 0 and ov["kpis"]["orders"] > 0
    assert {p["platform"] for p in ov["platforms"]} == {"tiktok", "shopee", "lazada"}
    prods = core.product_performance(f, START30, TODAY)
    assert {p["abc"] for p in prods} <= {"A", "B", "C"} and prods[0]["abc"] == "A"
    loss = {p["sku"]: p for p in prods}
    assert loss["SP009"]["margin"] < loss["SP004"]["margin"]  # low-margin combo vs lipstick


def test_pnl_matches_overview(frames):
    f = core.fact_lines(*frames, tz=TZ)
    ads = pl.DataFrame(schema={"day": pl.Date, "platform": pl.String, "amount": pl.Float64})
    p = core.pnl(f, ads, START30, TODAY, "week")
    ov = core.overview(f, START30, TODAY)
    assert abs(sum(r["net_profit"] for r in p["rows"]) - ov["kpis"]["profit"]) < 50


def test_cashflow_buckets(frames):
    o, _, s, _ = frames
    cf = core.cashflow(o, s, NOW, TZ, START90, TODAY)
    sm = cf["summary"]
    assert sm["settled"]["total"] > 0 and sm["pending_settlement"]["orders"] > 0 and sm["in_transit"]["orders"] > 0
    assert cf["mismatches"]["orders"] > 0  # mock injects deductions
    assert all(r["avg_settle_days"] > 0 for r in cf["settle_lag"])


def test_rfm_and_insights(frames):
    o, _, s, _ = frames
    r = core.rfm(o, NOW, TZ, date(2025, 12, 10), TODAY)
    assert r["customers"] > 0 and r["segments"]
    f = core.fact_lines(*frames, tz=TZ)
    ins = core.insights(f, core.cashflow(o, s, NOW, TZ, START90, TODAY), TODAY)
    assert any("đơn tiền về lệch" in i["title"] for i in ins)  # cảnh báo đơn hàng/tiền về
    assert not any("SP0" in i["title"] for i in ins)  # không còn cảnh báo sản phẩm
