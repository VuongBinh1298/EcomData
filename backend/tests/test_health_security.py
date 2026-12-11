import json
from datetime import date
from pathlib import Path

import polars as pl
import pytest

from app.analytics import core
from app.analytics.health import health_check, status_of
from app.security import hash_password, verify_password
from tests.conftest import TZ

PLAN = json.loads((Path(__file__).resolve().parents[2] / "data" / "plan_2026-12.json").read_text(encoding="utf-8"))
TH = {"max_cancel_pct": 5, "min_net_margin_pct": 10, "min_roas": 4, "pace_good_pct": 100, "pace_warn_pct": 90,
      "high_return_pct": 6}


def test_status_thresholds():
    assert status_of(1.05, 1, 0.9) == "good" and status_of(0.95, 1, 0.9) == "warn" and status_of(0.5, 1, 0.9) == "bad"
    assert status_of(0.03, 0.05, 0.075, higher_is_better=False) == "good"
    assert status_of(None, 1, 0.9) == "na"


def test_health_check_pacing(frames):
    f = core.fact_lines(*frames, tz=TZ)
    ads = pl.DataFrame({"day": [date(2026, 12, 1)], "platform": ["tiktok"], "amount": [1_000_000.0]})
    h = health_check(f, PLAN, date(2026, 12, 8), ads, TH)
    assert h["days_elapsed"] == 7 and h["days_remaining"] == 24
    # week 1 fully elapsed -> cumulative target equals the week-1 target, like the sheet's dashboard
    assert h["overall"]["target_to_date"] == 127_000_000
    assert {c["platform"] for c in h["channels"]} == {"tiktok", "shopee", "lazada"}
    assert abs(sum(c["target_to_date"] for c in h["channels"]) - 127_000_000) < 5
    assert h["weeks"][0]["state"] == "done" and h["weeks"][1]["state"] == "running"
    assert len(h["series"]) == 31 and h["series"][6]["cum_target"] == 127_000_000
    assert 0 <= h["score"] <= 100
    assert {m["key"] for m in h["metrics"]} >= {"aov", "cancel_rate", "roas", "net_margin"}


def test_password_hashing():
    h = hash_password("Secret123")
    assert verify_password("Secret123", h) and not verify_password("secret123", h)
    assert h != hash_password("Secret123")  # salted
