"""Product enrichment: one INSERT must not touch the same (platform, sku) twice."""
from app.sync import dedupe_skus


def test_duplicate_sku_keeps_last_row():
    rows = [{"sku": "A", "name": "old", "price": 1.0}, {"sku": "B", "price": 2.0}, {"sku": "A", "name": "new", "price": 3.0}]
    out = dedupe_skus(rows)
    assert sorted(r["sku"] for r in out) == ["A", "B"]
    assert next(r for r in out if r["sku"] == "A")["name"] == "new"


def test_rows_without_sku_are_dropped():
    assert dedupe_skus([{"sku": None}, {"sku": ""}, {"name": "x"}]) == []


def test_last_per_key_orders_and_settlements():
    from types import SimpleNamespace as NS
    from app.sync import _last_per_key
    rows = [NS(platform="tiktok", order_id="1", v=1), NS(platform="tiktok", order_id="2", v=2),
            NS(platform="tiktok", order_id="1", v=3)]
    out = _last_per_key(rows, lambda r: (r.platform, r.order_id))
    assert sorted((r.order_id, r.v) for r in out) == [("1", 3), ("2", 2)]
