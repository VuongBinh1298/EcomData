"""Phân loại trạng thái kết nối: connected / failed / lost / pending / off / mock."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.connections import evaluate

NOW = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def log(status, minutes_ago, error=None):
    t = NOW - timedelta(minutes=minutes_ago)
    return SimpleNamespace(status=status, started_at=t, finished_at=t, error=error)


def test_off_and_mock_are_not_connections():
    assert evaluate("shopee", "off", False, [], NOW, 10)["state"] == "off"
    assert evaluate("shopee", "mock", False, [], NOW, 10)["state"] == "mock"


def test_live_without_token_is_failed():
    assert evaluate("tiktok", "live", False, [], NOW, 10)["state"] == "failed"


def test_live_waiting_first_sync_is_pending():
    assert evaluate("tiktok", "live", True, [], NOW, 10)["state"] == "pending"


def test_recent_ok_sync_is_connected_and_names_the_shop():
    r = evaluate("tiktok", "live", True, [log("ok", 2)], NOW, 10, shop_name="Shop A")
    assert r["state"] == "connected"
    assert "Shop A" in r["message"]


def test_latest_error_before_any_success_is_failed():
    r = evaluate("tiktok", "live", True, [log("error", 1, "401 invalid token")], NOW, 10)
    assert r["state"] == "failed"
    assert "401" in r["message"]


def test_latest_error_after_success_is_lost():
    r = evaluate("tiktok", "live", True, [log("error", 1, "timeout"), log("ok", 11)], NOW, 10)
    assert r["state"] == "lost"


def test_no_success_for_several_intervals_is_lost():
    r = evaluate("tiktok", "live", True, [log("ok", 45)], NOW, 10)
    assert r["state"] == "lost"


def test_stale_threshold_has_a_30_minute_floor():
    # interval 5 min -> 3 intervals = 15 min, but floor is 30 min: 20 min ago is still connected
    assert evaluate("tiktok", "live", True, [log("ok", 20)], NOW, 5)["state"] == "connected"
