import asyncio
from datetime import date, datetime, timezone

import httpx

from app.analytics.wallet import kind, wallet_report
from app.connectors.shopee import ShopeeConnector, wallet_row

TZ = "Asia/Ho_Chi_Minh"


def tx(tid, ts, ttype, flow, amount, bal, tab="", order=""):
    return {"transaction_id": str(tid), "created_at": datetime.fromisoformat(ts).replace(tzinfo=timezone.utc),
            "transaction_type": ttype, "tab_type": tab, "money_flow": flow, "status": "COMPLETED",
            "amount": amount, "balance_after": bal, "order_id": order, "description": ""}


def test_kind():
    assert kind(tx(1, "2026-12-01T00:00", "ESCROW_VERIFIED_ADD", "MONEY_IN", 10, 10)) == "in"
    assert kind(tx(1, "2026-12-01T00:00", "ESCROW_VERIFIED_MINUS", "MONEY_OUT", -5, 5)) == "out"
    assert kind(tx(1, "2026-12-01T00:00", "SPM_DEDUCT", "MONEY_OUT", -5, 5)) == "out"
    assert kind(tx(1, "2026-12-01T00:00", "WITHDRAWAL_CREATED", "MONEY_OUT", -5, 0)) == "withdrawal"


def test_report_totals_balance_and_days():
    rows = [
        tx(1, "2026-12-01T03:00", "ESCROW_VERIFIED_ADD", "MONEY_IN", 100_000, 1_100_000, order="A"),
        tx(2, "2026-12-01T05:00", "SPM_DEDUCT", "MONEY_OUT", -30_000, 1_070_000),
        # 18:30 UTC ngày 01 = 01:30 ngày 02 giờ VN
        tx(3, "2026-12-01T18:30", "WITHDRAWAL_CREATED", "MONEY_OUT", -1_000_000, 70_000),
        tx(4, "2026-12-01T18:30", "WITHDRAWAL_COMPLETED", "MONEY_OUT", 0, 70_000),
    ]
    out = wallet_report(rows, None, date(2026, 12, 1), date(2026, 12, 3), TZ)
    s = out["summary"]
    assert s["money_in"] == {"total": 100_000, "count": 1}
    assert s["money_out"] == {"total": -30_000, "count": 1}
    assert s["withdrawal"] == {"total": -1_000_000, "count": 2}
    assert s["opening_balance"] == 1_000_000 and s["closing_balance"] == 70_000
    assert s["net"] == s["closing_balance"] - s["opening_balance"]
    d = {r["day"]: r for r in out["daily"]}
    assert d["2026-12-01"]["in"] == 100_000 and d["2026-12-01"]["balance"] == 1_070_000
    assert d["2026-12-02"]["withdrawal"] == -1_000_000 and d["2026-12-03"]["balance"] == 70_000  # số dư giữ nguyên
    assert out["transactions"][0]["transaction_id"] == "4"  # mới nhất trước


def test_report_empty_range_uses_previous_balance():
    prev = tx(9, "2026-11-20T00:00", "ESCROW_VERIFIED_ADD", "MONEY_IN", 5, 500)
    out = wallet_report([], prev, date(2026, 12, 1), date(2026, 12, 2), TZ)
    assert out["summary"]["opening_balance"] == 500 and out["summary"]["closing_balance"] == 500
    assert [r["balance"] for r in out["daily"]] == [500, 500]


def test_shopee_fetch_wallet_keeps_all_rows():
    item = {"transaction_id": 77, "status": "COMPLETED", "transaction_type": "SPM_DEDUCT", "money_flow": "MONEY_OUT",
            "transaction_tab_type": "wallet_wallet_payment", "amount": -2_000_000, "current_balance": 10,
            "create_time": 1797428849, "order_sn": "", "description": "Nạp tiền quảng cáo Shopee/Xu của Shop"}
    order = {**item, "transaction_id": 78, "transaction_type": "ESCROW_VERIFIED_ADD", "money_flow": "MONEY_IN",
             "amount": 5, "order_sn": "SN1"}
    c = ShopeeConnector(access_token="t")
    c.client = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json={"error": "", "response": {"transaction_list": [item, order], "more": False}})))
    a, b = datetime(2026, 12, 1, tzinfo=timezone.utc), datetime(2026, 12, 10, tzinfo=timezone.utc)
    rows = asyncio.run(c.fetch_wallet(a, b))
    assert [r["transaction_id"] for r in rows] == ["77", "78"]
    assert rows[0] == wallet_row(item) and rows[0]["tab_type"] == "wallet_wallet_payment" and rows[0]["balance_after"] == 10
    c.client = httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(
        200, json={"error": "", "response": {"transaction_list": [item, order], "more": False}})))
    assert [s.order_id for s in asyncio.run(c.fetch_settlements(a, b))] == ["SN1"]  # settlements vẫn chỉ theo đơn


def test_tiktok_wallet_rows_signed():
    from app.connectors.tiktok import wallet_row as tt
    a = tt({"id": "1", "type": "SETTLE", "amount": "3898674", "create_time": 1797383812, "status": "SUCCESS"})
    b = tt({"id": "2", "type": "WITHDRAW", "amount": "42989002", "create_time": 1797354147, "status": "SUCCESS"})
    assert a["amount"] == 3898674 and a["money_flow"] == "MONEY_IN" and kind(a) == "in"
    assert b["amount"] == -42989002 and kind(b) == "withdrawal" and b["balance_after"] is None


def test_lazada_wallet_rows():
    from app.connectors.lazada import payout_row, wallet_row as lz
    fee = lz({"transaction_number": "531781867585669", "fee_type": "16", "fee_name": "Commission", "amount": "-39,731.00",
              "transaction_type": "Orders-Lazada Fees", "paid_status": "Not Paid", "order_no": "531781867485669",
              "transaction_date": "16 Dec 2026"})
    credit = lz({"transaction_number": "531781867585669", "fee_type": "1", "fee_name": "Item Price Credit",
                 "amount": "100,000.00", "transaction_type": "Orders-Sales", "transaction_date": "16 Dec 2026"})
    pay = payout_row({"statement_number": "VN-2026-1215", "payout": "661976.00 VND", "paid": "1",
                      "created_at": "2026-12-16 02:20:47", "updated_at": "2026-12-16 02:20:47"})
    assert fee["transaction_id"] != credit["transaction_id"]  # cùng transaction_number, khác fee_type
    assert fee["amount"] == -39731 and kind(fee) == "out" and credit["amount"] == 100000 and kind(credit) == "in"
    assert pay["amount"] == -661976 and kind(pay) == "withdrawal" and pay["status"] == "paid"


def test_report_without_balance_and_failed_rows():
    rows = [tx(1, "2026-12-01T03:00", "SETTLE", "MONEY_IN", 500, None),
            tx(2, "2026-12-01T04:00", "WITHDRAW", "MONEY_OUT", -400, None),
            {**tx(3, "2026-12-01T05:00", "WITHDRAW", "MONEY_OUT", -999, None), "status": "FAILED"}]
    out = wallet_report(rows, None, date(2026, 12, 1), date(2026, 12, 1), TZ)
    s = out["summary"]
    assert s["money_in"]["total"] == 500 and s["withdrawal"] == {"total": -400, "count": 1}  # FAILED không cộng
    assert s["has_balance"] is False and s["opening_balance"] is None and out["daily"][0]["balance"] is None
    assert len(out["transactions"]) == 3  # vẫn hiện trong chi tiết


def test_report_all_platforms_drops_balance_and_splits_by_platform():
    rows = [{**tx(1, "2026-12-01T03:00", "ESCROW_VERIFIED_ADD", "MONEY_IN", 100, 1_100), "platform": "shopee"},
            {**tx(2, "2026-12-01T04:00", "SETTLE", "MONEY_IN", 50, None), "platform": "tiktok"},
            {**tx(3, "2026-12-01T05:00", "WITHDRAW", "MONEY_OUT", -40, None), "platform": "tiktok"}]
    out = wallet_report(rows, None, date(2026, 12, 1), date(2026, 12, 1), TZ, balance=False)
    s = out["summary"]
    assert s["has_balance"] is False and s["opening_balance"] is None and s["money_in"]["total"] == 150
    d = out["daily"][0]
    assert d["in_shopee"] == 100 and d["in_tiktok"] == 50 and d["out_tiktok"] == -40 and d["balance"] is None
    bp = {b["platform"]: b for b in out["by_platform"]}
    assert bp["tiktok"]["net"] == 10 and bp["shopee"]["in"] == 100
    assert {t["platform"] for t in out["by_type"]} == {"shopee", "tiktok"} and out["transactions"][0]["platform"] == "tiktok"
