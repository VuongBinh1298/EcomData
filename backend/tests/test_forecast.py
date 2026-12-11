from datetime import date

from app.analytics import core
from app.analytics.forecast import forecast
from tests.conftest import TZ


def test_forecast_runs(frames):
    f = core.fact_lines(*frames, tz=TZ)
    fc = forecast(f, date(2026, 12, 9), horizon=14)
    assert len([p for p in fc["total"] if "yhat" in p]) == 14
    assert fc["summary"]["next7"] > 0
    assert len(fc["skus"]) == 12
    assert all(s["next30"] >= 0 for s in fc["skus"])
