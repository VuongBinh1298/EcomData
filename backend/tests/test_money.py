from datetime import datetime, timezone

from app.analytics.money import money_overview, stage_of, wallet_position

UTC = timezone.utc


def w(tid, ts, ttype, amount, status="COMPLETED", bal=None, order=""):
    return {"transaction_id": str(tid), "created_at": datetime.fromisoformat(ts).replace(tzinfo=UTC), "transaction_type": ttype,
            "status": status, "amount": amount, "balance_after": bal, "order_id": order}


def test_stage_of():
    assert stage_of("Đang xử lý yêu cầu Trả hàng/ Hoàn tiền", "SHIPPING", "SHIPPED") == "dispute"
    assert stage_of("WAITING_FOR_COMPLETED_REFUND/RETURN", "DELIVERED", "DELIVERED") == "dispute"
    assert stage_of("ORDER_DELIVERED_AND_AWAITING_SETTLEMENT", "", "") == "delivered"
    assert stage_of("Đang chờ đơn hàng hoàn tất", "SHIPPING", "SHIPPED") == "shipping"
    assert stage_of("Đang chờ đơn hàng hoàn tất", "TO_SHIP", "READY_TO_SHIP") == "to_ship"
    assert stage_of("Đang chờ đơn hàng hoàn tất", "DELIVERED", "TO_CONFIRM_RECEIVE") == "delivered"
    assert stage_of("WAITING_FOR_PACKAGE_DELIVERY", "TO_SHIP", "AWAITING_SHIPMENT") == "to_ship"
    assert stage_of("WAITING_FOR_PACKAGE_DELIVERY", "", "") == "shipping"  # đơn chưa có trong DB
    assert stage_of("", "RETURNED", "TO_RETURN") == "dispute"
    assert stage_of("", "", "") == "other"


def test_wallet_position_shopee_uses_last_balance():
    rows = [w(1, "2026-12-01T00:00", "ESCROW_VERIFIED_ADD", 10, bal=110), w(2, "2026-12-02T00:00", "SPM_DEDUCT", -10, bal=100)]
    (x,) = wallet_position("shopee", rows)
    assert x["stage"] == "wallet" and x["amount"] == 100 and not x["estimated"]


def test_wallet_position_tiktok_settles_since_last_withdraw():
    rows = [w(1, "2026-12-01T00:00", "SETTLE", 50, "SUCCESS"), w(2, "2026-12-02T00:00", "WITHDRAW", -50, "SUCCESS"),
            w(3, "2026-12-03T00:00", "SETTLE", 30, "SUCCESS"), w(4, "2026-12-04T00:00", "WITHDRAW", -30, "PROCESSING"),
            w(5, "2026-12-05T00:00", "SETTLE", 7, "SUCCESS"), w(6, "2026-12-05T01:00", "SETTLE", 99, "FAILED")]
    got = {x["stage"]: x for x in wallet_position("tiktok", rows)}
    assert got["wallet"]["amount"] == 7 and got["wallet"]["estimated"]
    assert got["withdrawing"]["amount"] == 30  # lệnh rút đang xử lý


def test_wallet_position_lazada_not_paid():
    rows = [w("a", "2026-12-01T00:00", "Item Price Credit", 100, "Not Paid", order="O1"),
            w("b", "2026-12-01T00:00", "Commission", -10, "Not Paid", order="O1"),
            w("c", "2026-11-30T00:00", "Item Price Credit", 500, "paid", order="O0"),
            w("p", "2026-12-01T00:00", "PAYOUT", -90, "Not Paid")]
    got = {x["stage"]: x for x in wallet_position("lazada", rows)}
    assert got["wallet"]["amount"] == 90 and got["wallet"]["items"] == 1 and "withdrawing" not in got


def test_money_overview_totals():
    now = datetime(2026, 12, 16, tzinfo=UTC)
    pending = [{"platform": "shopee", "order_id": "A", "stage": "shipping", "amount": 200, "api_status": "", "order_status": "SHIPPED",
                "order_created_at": datetime(2026, 12, 10, tzinfo=UTC), "estimated": False},
               {"platform": "lazada", "order_id": "B", "stage": "to_ship", "amount": 50, "api_status": "", "order_status": "ready",
                "order_created_at": None, "estimated": True}]
    pos = {"shopee": [{"stage": "wallet", "amount": 1000, "items": 0, "estimated": False, "method": "m"}], "lazada": []}
    out = money_overview(("shopee", "lazada"), pos, pending, {}, now)
    s = out["summary"]
    assert s["total"] == 1250 and s["wallet"] == 1000 and s["in_flow"] == 250
    assert s["by_platform"]["lazada"] == {"total": 50, "in_flow": 50, "wallet": 0}
    m = {r["stage"]: r for r in out["matrix"]}
    assert m["wallet"]["total"] == 1000 and m["to_ship"]["lazada"]["estimated"] and m["shipping"]["shopee"]["amount"] == 200
    assert out["items"][0]["order_id"] == "A" and out["items"][0]["age_days"] == 6.0
