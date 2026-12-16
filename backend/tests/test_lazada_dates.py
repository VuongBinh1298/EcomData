from datetime import datetime, timedelta, timezone

import pytest

from app.connectors.lazada import _dt

VN = timezone(timedelta(hours=7))


def test_order_format():
    assert _dt("2026-12-11 10:20:30 +0700") == datetime(2026, 12, 11, 10, 20, 30, tzinfo=VN)


@pytest.mark.parametrize("v,exp", [("11 Dec 2026", datetime(2026, 12, 11)),
                                   ("01 Nov 2026 08:05", datetime(2026, 11, 1, 8, 5)),
                                   ("1 Nov 2026 08:05:09", datetime(2026, 11, 1, 8, 5, 9))])
def test_finance_format(v, exp):
    d = _dt(v)
    assert d.utcoffset() == timedelta(hours=7) and d.replace(tzinfo=None) == exp


def test_empty_and_bad():
    assert _dt("") is None and _dt(None) is None
    with pytest.raises(ValueError):
        _dt("not a date")


def test_lazada_shipped_back_variants_are_returned():
    from app.connectors.lazada import map_status
    assert map_status("shipped_back_success") == "RETURNED"
    assert map_status("shipped_back_failed") == "RETURNED"
    assert map_status("shipped_back") == "RETURNED"
    assert map_status("shipped") == "SHIPPING" and map_status("ready_to_ship") == "TO_SHIP"
