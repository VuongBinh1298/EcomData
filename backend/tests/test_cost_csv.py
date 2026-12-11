import pytest
from fastapi import HTTPException

from app.api.routes import parse_cost_csv


def test_barcode_header_is_the_key():
    rows = parse_cost_csv("barcode,cost_price,name\n893531206817,49171.57,Táo Đỏ Sấy Khô\n")
    assert [(r.sku, r.cost_price, r.name) for r in rows] == [("893531206817", 49171.57, "Táo Đỏ Sấy Khô")]


def test_legacy_sku_header_still_accepted():
    rows = parse_cost_csv("sku,cost_price\n8935319205353,13780.26\n")
    assert rows[0].sku == "8935319205353" and rows[0].cost_price == 13780.26


def test_blank_barcode_rows_are_skipped():
    rows = parse_cost_csv("barcode,cost_price\n,100\n8935319205353,200\n")
    assert [r.sku for r in rows] == ["8935319205353"]


def test_missing_cost_column_is_rejected():
    with pytest.raises(HTTPException) as e:
        parse_cost_csv("barcode,price\n8935319205353,200\n")
    assert e.value.status_code == 400
