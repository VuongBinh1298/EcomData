"""Dòng tiền ví sàn: tiền vào / tiền ra / rút tiền / số dư, từ bảng wallet_transactions (số thật của API ví).

Shopee: get_wallet_transaction_list (có số dư sau mỗi giao dịch). TikTok: finance/withdrawals (SETTLE/WITHDRAW, không có số dư).
Lazada: finance/transaction/details + payout/status (không có số dư theo giao dịch).
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

# Nhóm như tab "Dòng tiền" trên Seller Center (transaction_tab_type của Shopee)
TAB_LABEL = {
    "wallet_order_income": "Doanh thu đơn hàng",
    "wallet_withdrawals": "Rút tiền",
    "wallet_wallet_payment": "Thanh toán từ ví",
    "wallet_adjustment_filter": "Điều chỉnh",
    "wallet_refund_from_order": "Hoàn tiền đơn hàng",
    "payout": "Thanh toán về ngân hàng",
    "Orders-Sales": "Đơn hàng: doanh thu",
    "Orders-Lazada Fees": "Đơn hàng: phí Lazada",
    "Orders-Marketing Fees": "Đơn hàng: phí marketing",
    "Orders-Logistics": "Đơn hàng: vận chuyển",
    "Other Services-Lazada Fees": "Dịch vụ khác: phí Lazada",
    "Other Services-Marketing Fees": "Dịch vụ khác: marketing",
    "Refunds-Sales": "Hoàn tiền: doanh thu",
}
TYPE_LABEL = {
    "ESCROW_VERIFIED_ADD": "Doanh thu từ đơn hàng",
    "ESCROW_VERIFIED_MINUS": "Doanh thu âm từ đơn hàng",
    "WITHDRAWAL_CREATED": "Rút tiền (tạo lệnh)",
    "WITHDRAWAL_COMPLETED": "Rút tiền (hoàn tất)",
    "WITHDRAWAL_CANCELLED": "Rút tiền bị huỷ",
    "SPM_DEDUCT": "Nạp tiền quảng cáo Shopee / Xu",
    "FSF_COST_PASSING_DEDUCT": "Điều chỉnh phí vận chuyển",
    # TikTok
    "SETTLE": "Tiền đối soát vào số dư",
    "WITHDRAW": "Rút về ngân hàng",
    "TRANSFER": "Chuyển tiền",
    "REVERSE": "Hoàn lệnh rút",
    # Lazada
    "PAYOUT": "Thanh toán về ngân hàng",
    "Item Price Credit": "Tiền hàng",
    "Commission": "Phí cố định (hoa hồng)",
    "Payment Fee": "Phí thanh toán",
    "Campaign Fee": "Phí chiến dịch",
    "Promotional Charges Flexi-Combo": "Khuyến mãi Flexi-Combo",
    "Promotional Charges Vouchers": "Khuyến mãi voucher",
    "Sponsored Affiliates": "Tiếp thị liên kết",
    "Infrastructure Fee - Auto": "Phí hạ tầng",
    "Strategic Seller Program Participation Fee": "Phí tham gia Strategic Seller Program",
    "Wrong Shipping Fee Adjustment": "Điều chỉnh phí ship sai",
    "LazCoins Discount": "Giảm giá LazCoins",
    "LazCoins Discount Promotion Fee": "Phí khuyến mãi LazCoins",
    "Lazada Funded Commission from Seller Virtual Credit": "Hoa hồng Lazada tài trợ (Seller Virtual Credit)",
    "Seller Virtual Credit-LazCoins Discount Rebate": "Hoàn giảm giá LazCoins (Seller Virtual Credit)",
    "Shipping Fee Subsidy (By Seller)": "Hỗ trợ phí ship (shop chịu)",
    "LazCoins Discount-Affiliates Service Fee": "Phí dịch vụ affiliate LazCoins",
    "Price Cut Discount": "Giảm giá trực tiếp",
    "Seller Virtual Credit - Co-fund Price Cut": "Đồng tài trợ giảm giá (Seller Virtual Credit)",
    "Sponsored Affiliates Refund": "Hoàn phí tiếp thị liên kết",
    "Product 360 Boost": "Product 360 Boost",
    "Buyer Review Incentive": "Thưởng đánh giá cho người mua",
}
FAILED = {"FAILED", "FAIL", "CANCELLED", "CANCELED", "REJECTED"}  # không làm đổi số dư → không cộng vào tổng


def kind(r: dict) -> str:
    """in = tiền vào; withdrawal = rút về ngân hàng; out = mọi khoản trừ khác (QC, điều chỉnh, doanh thu âm)."""
    t = r.get("transaction_type") or ""
    if t.startswith("WITHDRAW") or t == "PAYOUT" or r.get("tab_type") in ("wallet_withdrawals", "payout"):
        return "withdrawal"
    if r.get("money_flow") == "MONEY_IN" or (not r.get("money_flow") and r["amount"] > 0):
        return "in"
    return "out"


def _r(v: float) -> float:
    return round(v, 0)


def wallet_report(rows: list[dict], prev: dict | None, start: date, end: date, tz: str | ZoneInfo,
                  balance: bool = True) -> dict:
    """rows: giao dịch có created_at trong [start, end] (giờ địa phương); prev: giao dịch cuối trước start (số dư đầu kỳ).

    Số tiền có dấu (tiền ra âm). Tổng = tổng amount theo nhóm (bỏ giao dịch thất bại/huỷ); số dư lấy từ balance_after
    của API, không tự cộng dồn — sàn không trả số dư thì opening/closing/balance = None.
    balance=False (tab Tổng, gộp nhiều sàn): bỏ số dư — không cộng số dư một sàn với dòng tiền sàn khác.
    Dòng có key "platform" → thêm by_platform và daily in_<sàn> / out_<sàn> (out gồm cả rút tiền).
    """
    z = ZoneInfo(tz) if isinstance(tz, str) else tz
    if not balance:
        rows, prev = [{**r, "balance_after": None} for r in rows], None
    rows = sorted(rows, key=lambda r: (r["created_at"], int(r["transaction_id"]) if str(r["transaction_id"]).isdigit() else 0))
    day_of = lambda r: r["created_at"].astimezone(z).date()  # noqa: E731

    if rows and rows[0].get("balance_after") is not None:
        opening = rows[0]["balance_after"] - rows[0]["amount"]
    else:
        opening = prev.get("balance_after") if prev else None
    closing = next((r["balance_after"] for r in reversed(rows) if r.get("balance_after") is not None), opening)

    tot = {"in": 0.0, "out": 0.0, "withdrawal": 0.0}
    cnt = {"in": 0, "out": 0, "withdrawal": 0}
    days: dict[date, dict] = defaultdict(lambda: {"in": 0.0, "out": 0.0, "withdrawal": 0.0, "balance": None})
    types: dict[tuple, dict] = {}
    per: dict[str, dict] = {}
    for r in rows:
        if (r.get("status") or "").upper() in FAILED:
            continue
        k, a = kind(r), r["amount"]
        tot[k] += a
        cnt[k] += 1
        d = days[day_of(r)]
        d[k] += a
        if r.get("balance_after") is not None:
            d["balance"] = r["balance_after"]
        pf = r.get("platform") or ""
        if pf:
            side = "in" if k == "in" else "out"
            d[f"{side}_{pf}"] = d.get(f"{side}_{pf}", 0.0) + a
            b = per.setdefault(pf, {"platform": pf, "in": 0.0, "out": 0.0, "withdrawal": 0.0, "count": 0})
            b[k] += a
            b["count"] += 1
        t = types.setdefault((pf, r["transaction_type"], r.get("tab_type") or "", k), {
            "platform": pf, "transaction_type": r["transaction_type"], "kind": k,
            "label": TYPE_LABEL.get(r["transaction_type"], r["transaction_type"] or "Khác"),
            "group": TAB_LABEL.get(r.get("tab_type") or "", r.get("tab_type") or "–"), "count": 0, "amount": 0.0})
        t["count"] += 1
        t["amount"] += a

    daily, bal, cur = [], opening, start
    while cur <= end:
        d = days.get(cur)
        if d and d["balance"] is not None:
            bal = d["balance"]
        daily.append({"day": cur.isoformat(), "in": _r(d["in"]) if d else 0, "out": _r(d["out"]) if d else 0,
                      "withdrawal": _r(d["withdrawal"]) if d else 0, "balance": bal,
                      **({k: _r(v) for k, v in d.items() if k.startswith(("in_", "out_"))} if d else {})})
        cur += timedelta(days=1)

    return {
        "summary": {
            "money_in": {"total": _r(tot["in"]), "count": cnt["in"]},
            "money_out": {"total": _r(tot["out"]), "count": cnt["out"]},
            "withdrawal": {"total": _r(tot["withdrawal"]), "count": cnt["withdrawal"]},
            "net": _r(sum(tot.values())),
            "opening_balance": opening, "closing_balance": closing,
            "has_balance": any(r.get("balance_after") is not None for r in rows) or opening is not None,
        },
        "daily": daily,
        "by_platform": [{**b, **{k: _r(b[k]) for k in ("in", "out", "withdrawal")}, "net": _r(b["in"] + b["out"] + b["withdrawal"])}
                        for b in per.values()],
        "by_type": sorted(({**t, "amount": _r(t["amount"])} for t in types.values()), key=lambda t: -abs(t["amount"])),
        "transactions": [{
            "created_at": r["created_at"].isoformat(), "transaction_id": str(r["transaction_id"]), "kind": kind(r),
            "platform": r.get("platform") or "",
            "label": TYPE_LABEL.get(r["transaction_type"], r["transaction_type"]),
            "group": TAB_LABEL.get(r.get("tab_type") or "", r.get("tab_type") or ""), "description": r.get("description", ""),
            "order_id": r.get("order_id", ""), "status": r.get("status", ""), "amount": r["amount"],
            "balance_after": r.get("balance_after")} for r in reversed(rows)],
    }


def local_bounds(start: date, end: date, tz: str | ZoneInfo) -> tuple[datetime, datetime]:
    z = ZoneInfo(tz) if isinstance(tz, str) else tz
    return (datetime.combine(start, datetime.min.time(), z), datetime.combine(end + timedelta(days=1), datetime.min.time(), z))
