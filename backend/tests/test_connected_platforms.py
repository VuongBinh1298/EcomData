"""Only platforms with a live connection feed statistics; mock/off platforms are excluded."""
import polars as pl

from app.analytics import service
from app.config import settings


def test_connected_platforms_follow_source_setting(monkeypatch):
    monkeypatch.setattr(settings, "tiktok_source", "live")
    monkeypatch.setattr(settings, "shopee_source", "mock")
    monkeypatch.setattr(settings, "lazada_source", "off")
    assert service.connected_platforms() == ("tiktok",)


def test_only_platforms_drops_unconnected_rows():
    df = pl.DataFrame({"platform": ["tiktok", "shopee", "lazada", "tiktok"], "v": [1, 2, 3, 4]})
    out = service.only_platforms(df, ("tiktok",))
    assert out["platform"].to_list() == ["tiktok", "tiktok"]
    assert out["v"].to_list() == [1, 4]


def test_only_platforms_keeps_schema_when_empty():
    df = pl.DataFrame(schema={"platform": pl.String, "v": pl.Float64})
    out = service.only_platforms(df, ("tiktok",))
    assert out.height == 0 and out.schema == df.schema
