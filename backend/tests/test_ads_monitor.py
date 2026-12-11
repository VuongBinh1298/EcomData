from datetime import date, timedelta

import polars as pl

from app.analytics import core

TODAY = date(2026, 12, 10)  # hôm qua = 09/12; 7 ngày gần nhất = 03–09/12; 7 ngày trước = 26/11–02/12
ADS_COLS = {"platform": pl.String, "day": pl.Date, "amount": pl.Float64, "attributed_gmv": pl.Float64,
            "gmvmax_cost": pl.Float64, "impressions": pl.Float64, "clicks": pl.Float64}


def _ads(rows):
    return pl.DataFrame(rows, schema=ADS_COLS, orient="row")


def _keys(r, channel=None):
    return {(a["channel"], a["key"]) for a in r["alerts"] if channel is None or a["channel"] == channel}


def test_gmvmax_week_drop_below_target_and_yesterday_drop():
    rows = []
    # 26/11–02/12: chi 100, doanh thu 500 → ROAS 5
    for i in range(7):
        d = date(2026, 11, 26) + timedelta(days=i)
        rows.append(("tiktok", d, 100.0, 500.0, 100.0, 0.0, 0.0))
    # 03–08/12: chi 100, doanh thu 200 → ROAS 2
    for i in range(6):
        rows.append(("tiktok", date(2026, 12, 3 + i), 100.0, 200.0, 100.0, 0.0, 0.0))
    # 09/12 (hôm qua): chi 100, không doanh thu
    rows.append(("tiktok", date(2026, 12, 9), 100.0, 0.0, 100.0, 0.0, 0.0))
    r = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    keys = _keys(r, "tiktok_gmvmax")
    assert ("tiktok_gmvmax", "roas_week_drop") in keys
    assert ("tiktok_gmvmax", "roas_below_target") in keys
    assert ("tiktok_gmvmax", "roas_day_drop") in keys
    assert ("tiktok_gmvmax", "spend_no_revenue_yday") in keys
    gm = r["channels"][0]
    roas_row = next(c for c in gm["compare"] if c["metric"] == "roas")
    assert roas_row["target"] == 4.0 and roas_row["status"] == "dưới target"
    assert all(a["suggestion"] for a in r["alerts"])  # mỗi cảnh báo có đề xuất


def test_channels_are_separate_basic_impressions_drop_only_affects_basic():
    rows = []
    for i in range(1, 9):  # 02–09/12, BASIC chỉ có impressions/clicks, không có GMV Max
        d = date(2026, 12, 1 + i)
        rows.append(("tiktok", d, 100.0, None, 0.0, 2000.0, 30.0))
    rows[-1] = ("tiktok", date(2026, 12, 9), 100.0, None, 0.0, 500.0, 30.0)  # hôm qua giảm mạnh
    r = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    assert ("tiktok_basic", "impr_day_drop") in _keys(r, "tiktok_basic")
    assert not [k for k in _keys(r, "tiktok_gmvmax") if k[1] != "no_data"]  # GMV Max không bị lẫn cảnh báo
    basic = r["channels"][1]
    assert "roas" not in basic["current"]  # BASIC không có ROAS
    assert basic["current"]["ctr"] == 0.0168  # 03–08/12: 6×2000 imp + 09/12: 500 imp = 12.500; clicks 7×30 = 210


def test_no_data_and_stale_when_empty():
    r = core.ads_monitor(None, TODAY, min_roas=4.0)
    keys = _keys(r)
    assert ("tiktok_gmvmax", "no_data") in keys and ("tiktok_basic", "no_data") in keys
    assert ("tiktok", "stale") in keys
    assert r["data_through"] is None


def test_stale_when_last_day_too_old():
    rows = [("tiktok", date(2026, 12, 1), 100.0, 300.0, 100.0, 0.0, 0.0)]
    r = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    assert ("tiktok", "stale") in _keys(r)
    assert r["data_through"] == date(2026, 12, 1)


def test_fresh_data_has_no_stale_alert():
    rows = [("tiktok", date(2026, 12, 9), 100.0, 300.0, 100.0, 0.0, 0.0)]
    r = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    assert ("tiktok", "stale") not in _keys(r)


def test_ctr_not_judged_when_no_clicks_reported():
    rows = [("tiktok", date(2026, 12, 1) + timedelta(days=i), 100.0, None, 0.0, 2000.0, 0.0) for i in range(1, 9)]
    r = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    keys = _keys(r, "tiktok_basic")
    assert not {k for k in keys if k[1].startswith("ctr")}  # không có clicks → không cảnh báo CTR giả
    ctr = next(c for c in r["channels"][1]["compare"] if c["metric"] == "ctr")
    assert ctr["status"] == "chưa đủ dữ liệu"


def test_report_summary_line_per_channel():
    from app.analytics.ads_watch import summarize

    rows = [("tiktok", date(2026, 12, 9), 100.0, 400.0, 100.0, 0.0, 0.0),
            ("tiktok", date(2026, 12, 8), 50.0, None, 0.0, 1000.0, 5.0)]
    mon = core.ads_monitor(_ads(rows), TODAY, min_roas=4.0)
    line = summarize(mon)
    assert "TikTok GMV Max: chi 100đ, ROAS 4.00" in line
    assert "TikTok BASIC: chi 50đ, CTR 0.50%" in line  # 5 clicks / 1.000 impressions
