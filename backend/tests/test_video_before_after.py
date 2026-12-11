"""Kiểm tra công thức so trước/sau điều chỉnh. Dữ liệu trong test là mẫu tổng hợp để kiểm tra phép tính, không phải số liệu báo cáo."""
from datetime import date, timedelta

import polars as pl

from app.analytics import core

S = {"day": pl.Date, "campaign_id": pl.String, "item_id": pl.String, "title": pl.String,
     "cost": pl.Float64, "gross_revenue": pl.Float64, "orders": pl.Float64}
CHANGE = date(2026, 12, 1)


def _df(rows):
    return pl.DataFrame(rows, schema=S, orient="row")


def _daily(item, day, cost, rev, title="V"):
    return (day, "C1", item, title, float(cost), float(rev), 1.0)


def test_roi_is_weighted_sum_not_average():
    rows = [_daily("A", CHANGE - timedelta(days=1), 100_000, 200_000),   # before ROI 2.0
            _daily("A", CHANGE - timedelta(days=2), 300_000, 300_000),   # before tổng: 400k chi, 500k DT → 1.25
            ]
    rows += [_daily("A", CHANGE + timedelta(days=i), 100_000, 400_000) for i in range(5)]  # after ROI 4.0
    r = core.video_before_after(_df(rows), CHANGE, today=CHANGE + timedelta(days=6))
    v = r["videos"][0]
    assert v["before_roi"] == 1.25 and v["after_roi"] == 4.0
    assert v["roi_change"] == 2.75 and v["status"] == "cải thiện"


def test_not_ready_before_five_days():
    rows = [_daily("A", CHANGE + timedelta(days=i), 100_000, 400_000) for i in range(2)]
    r = core.video_before_after(_df(rows), CHANGE, today=CHANGE + timedelta(days=3))
    assert r["ready"] is False and r["after_days"] == 3  # hôm qua = ngày thứ 3 sau điều chỉnh
    assert r["videos"][0]["status"] == "chưa đủ ngày sau điều chỉnh"


def test_small_sample_and_worse():
    rows = [_daily("B", CHANGE - timedelta(days=1), 500_000, 1_000_000),
            _daily("B", CHANGE, 500_000, 500_000), _daily("B", CHANGE + timedelta(days=1), 500_000, 500_000),
            _daily("B", CHANGE + timedelta(days=2), 500_000, 500_000), _daily("B", CHANGE + timedelta(days=3), 500_000, 500_000),
            _daily("B", CHANGE + timedelta(days=4), 500_000, 500_000)]
    r = core.video_before_after(_df(rows), CHANGE, today=CHANGE + timedelta(days=7))
    assert r["ready"] is True and r["videos"][0]["status"] == "xấu đi"  # 2.0 → 1.0


def test_video_outside_windows_ignored_and_empty():
    r = core.video_before_after(None, CHANGE, today=CHANGE + timedelta(days=7))
    assert r["videos"] == [] and r["ready"] is True
    rows = [_daily("C", CHANGE - timedelta(days=30), 999_999, 1)]
    assert core.video_before_after(_df(rows), CHANGE, today=CHANGE + timedelta(days=7))["videos"] == []
