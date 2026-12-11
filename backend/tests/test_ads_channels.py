from datetime import date

import polars as pl

from app.analytics import core

ADS_COLS = {"platform": pl.String, "day": pl.Date, "amount": pl.Float64, "attributed_gmv": pl.Float64,
            "gmvmax_cost": pl.Float64, "impressions": pl.Float64, "clicks": pl.Float64}


def _ads(rows):
    return pl.DataFrame(rows, schema=ADS_COLS, orient="row")


def test_split_channels_and_roas():
    ads = _ads([
        ("tiktok", date(2026, 12, 1), 1000.0, 3000.0, 600.0, 0.0, 0.0),   # 600 GMV Max + 400 BASIC
        ("tiktok", date(2026, 12, 2), 500.0, 0.0, 0.0, 2000.0, 10.0),     # BASIC thuần
    ])
    r = core.ads_channels(ads, date(2026, 12, 1), date(2026, 12, 2), min_roas=4.0)
    gm, basic = r["channels"]
    assert gm["spend"] == 600 and gm["revenue"] == 3000 and gm["roas"] == 5.0
    assert basic["spend"] == 900 and basic["impressions"] == 2000 and basic["clicks"] == 10
    assert basic["ctr"] == 0.005 and basic["cpc"] == 90.0
    assert r["total_spend"] == 1500


def test_low_roas_alert_and_basic_unmeasured():
    ads = _ads([("tiktok", date(2026, 12, 1), 1000.0, 1000.0, 1000.0, 0.0, 0.0)])
    r = core.ads_channels(ads, date(2026, 12, 1), date(2026, 12, 1), min_roas=4.0)
    titles = [x["title"] for x in r["recommendations"]]
    assert "ROAS GMV Max dưới ngưỡng" in titles
    assert all(x["detail"] for x in r["recommendations"])  # mỗi đề xuất có cách tính/số liệu


def test_wasted_gmvmax_days_flagged():
    ads = _ads([("tiktok", date(2026, 12, 1), 300.0, 0.0, 300.0, 0.0, 0.0)])
    r = core.ads_channels(ads, date(2026, 12, 1), date(2026, 12, 1), min_roas=4.0)
    assert any("không có doanh thu" in x["title"] for x in r["recommendations"])


def test_empty_range():
    r = core.ads_channels(None, date(2026, 12, 1), date(2026, 12, 3), min_roas=4.0)
    assert r["daily"] == [] and r["recommendations"][0]["title"] == "Chưa có dữ liệu ads trong kỳ"
