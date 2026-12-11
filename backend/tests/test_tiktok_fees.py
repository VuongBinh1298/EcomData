"""TikTok statement transactions carry flat fee fields (API 202309), not a nested fee_breakdown."""
from app.connectors.tiktok import TikTokConnector


def test_fees_mapped_from_flat_fields_as_positive_costs():
    t = {"platform_commission_amount": -1000, "transaction_fee_amount": -200, "fee_amount": -1500,
         "shipping_cost_amount": -300, "settlement_amount": 24194}
    f = TikTokConnector._fees(t)
    assert f == {"commission_fee": 1000, "transaction_fee": 200, "service_fee": 300,
                 "shipping_fee_seller": 300, "escrow_amount": 24194}


def test_adjustment_row_without_fee_fields_returns_none():
    assert TikTokConnector._fees({"adjustment_amount": 500}) is None
