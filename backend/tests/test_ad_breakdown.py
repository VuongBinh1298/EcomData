from datetime import date

import polars as pl

from app.analytics import core

S = {"day": pl.Date, "channel": pl.String, "campaign_id": pl.String, "campaign_name": pl.String, "ad_id": pl.String,
     "ad_name": pl.String, **{c: pl.Float64 for c in ("spend", "revenue", "orders", "impressions", "clicks", "conversions",
                                                       "video_views", "video_2s", "video_6s")}}


def _df(rows):
    return pl.DataFrame(rows, schema=S, orient="row")


def _row(day, ch, cid, cname, aid, aname, spend=0, rev=0, imp=0, clk=0, conv=0, views=0, v2=0, v6=0):
    return (day, ch, cid, cname, aid, aname, float(spend), float(rev), 0.0, float(imp), float(clk), float(conv), float(views), float(v2), float(v6))


D = date(2026, 12, 5)


def test_gmvmax_campaign_and_videos_split_and_status():
    rows = [
        _row(D, "gmvmax", "C1", "GMV A", "", "", spend=1000, rev=5000),
        _row(D, "basic", "C2", "BASIC B", "V1", "Video 1", spend=300, imp=5000, clk=50, conv=0, views=2000, v2=600, v6=200),
        _row(D, "basic", "C2", "BASIC B", "V2", "Video 2", spend=100, imp=2000, clk=5, conv=1, views=500, v2=50, v6=10),
    ]
    r = core.ad_breakdown(_df(rows), D, D, min_roas=4.0)
    gm, basic = r["channels"]
    assert gm["channel"] == "gmvmax" and basic["channel"] == "basic"  # không gộp
    assert gm["campaigns"][0]["roas"] == 5.0 and gm["campaigns"][0]["status"] == "đạt"
    assert gm["campaigns"][0]["videos"] == []  # GMV Max không có video cấp ad
    c2 = basic["campaigns"][0]
    assert c2["name"] == "BASIC B" and c2["spend"] == 400 and c2["ctr"] == 0.0079  # 55 clicks / 7000 imp
    v1, v2 = c2["videos"]
    assert v1["name"] == "Video 1" and v1["hook_rate"] == 0.3 and v1["hold_rate_6s"] == 0.1
    assert v1["status"] == "chưa chuyển đổi"  # 0 conv, đủ impressions
    assert v2["status"] == "CTR thấp" and v2["ctr"] == 0.0025  # 5 clicks / 2000 impr < 1%


GS = {"window_start": pl.Date, "window_end": pl.Date, "campaign_id": pl.String, "item_id": pl.String, "title": pl.String,
      "creator": pl.String, "content_type": pl.String, "delivery_status": pl.String, "cost": pl.Float64, "orders": pl.Float64,
      "gross_revenue": pl.Float64, "roi": pl.Float64, "cost_per_order": pl.Float64, "product_impressions": pl.Float64,
      "product_clicks": pl.Float64, "product_click_rate": pl.Float64, "ad_click_rate": pl.Float64, "ad_conversion_rate": pl.Float64,
      "view_2s_rate": pl.Float64, "view_6s_rate": pl.Float64, "view_p100_rate": pl.Float64}


def test_gmvmax_video_rows_use_api_values_only():
    # Giá trị thật từ gmv_max/report (cấp item_id), campaign Cherry_02-10, 10/11–09/12/2026.
    # Tỷ lệ API trả theo % (ví dụ 69.25), connector đã chia 100 trước khi lưu.
    W = (date(2026, 11, 10), date(2026, 12, 9))
    row1 = (*W, "1877941430639041", "7701888450416381192", "Cherry Khô Chile Oh Smile Nuts", "NGỌC NHI", "VIDEO", "DELIVERING",
            17688598.0, 957.0, 93641961.0, 5.29, 18483.0, 59918.0, 3544.0, 0.0591, 0.0591, 0.1442, 0.6925, 0.4367, 0.0646)
    card = (*W, "1877941430639041", "-1", "", "", "PRODUCT_CARD", "DELIVERING", 1000.0, 1.0, 2000.0, 2.0, 1000.0, 10.0, 1.0, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1)
    v = pl.DataFrame([row1, card], schema=GS, orient="row")
    out = core.gmvmax_video_rows(v, min_roas=4.0)["1877941430639041"]
    assert len(out) == 1  # thẻ sản phẩm (PRODUCT_CARD) bị loại
    x = out[0]
    assert x["name"] == "Cherry Khô Chile Oh Smile Nuts" and x["creator"] == "NGỌC NHI"
    assert x["roas"] == 5.29 and x["status"] == "đạt"
    assert x["view_2s"] == 0.6925 and x["view_6s"] == 0.4367 and x["view_p100"] == 0.0646
    assert x["spend"] == 17688598.0 and x["orders"] == 957.0
