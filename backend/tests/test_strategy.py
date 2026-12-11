from datetime import date, timedelta

import polars as pl

from app.analytics import core, strategy
from tests.conftest import TZ

END = date(2026, 12, 8)
START = END - timedelta(days=59)


def _ads(roas: float, platform="tiktok"):
    days = [START + timedelta(days=i) for i in range(60)]
    spend = [1_000_000 + 400_000 * (i % 7) for i in range(60)]
    return pl.DataFrame({"day": days, "platform": [platform] * 60, "amount": [float(s) for s in spend],
                         "attributed_gmv": [s * roas for s in spend], "source": ["mock"] * 60})


def test_breakeven_and_actions(frames):
    f = core.fact_lines(*frames, tz=TZ)
    good = {r["platform"]: r for r in strategy.unit_economics_and_budget(f, _ads(9.0), START, END, 0.10, None)}["tiktok"]
    assert abs(good["breakeven_roas"] - 1 / good["cm_rate"]) < 0.02
    assert good["target_roas"] > good["breakeven_roas"]
    assert good["marginal_roas"] <= good["roas_attributed"]  # diminishing returns cap
    assert good["action"] == "Tăng ngân sách" and good["recommended_daily"] > good["avg_daily_spend"]
    bad = {r["platform"]: r for r in strategy.unit_economics_and_budget(f, _ads(1.2), START, END, 0.10, None)}["tiktok"]
    assert bad["action"] == "Giảm ngân sách" and bad["recommended_daily"] < bad["avg_daily_spend"]


def test_trend_matching_avoids_substring_noise():
    sig = {"as_of": "2026-12-09", "hashtags": [{"rank": 1, "hashtag": "matchalatte"}, {"rank": 2, "hashtag": "granola"},
                                               {"rank": 3, "hashtag": "traicaysay"}, {"rank": 4, "hashtag": "bienhoa"}]}
    plan = {"skus": [{"name": "Granola Siêu Hạt Hủ 500g", "group": "Hạt, granola & khác", "weeks": []},
                     {"name": "Chà là nguyên cành 500g", "group": "Chà là", "weeks": []}]}
    tags = [h["hashtag"] for h in strategy.trends(sig, plan, [])["hashtags"]]
    assert tags == ["granola", "traicaysay"]


def test_seasonality_detects_double_days(frames):
    f = core.fact_lines(*frames, tz=TZ)
    s = strategy.seasonality(f, END, [{"date": "2026-12-12", "name": "12.12"}])
    assert s["uplift"]["double_day"] > 2 and s["events"][0]["uplift"] > 2
