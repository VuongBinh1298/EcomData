"""Dòng tiền tổng: tiền trong ví sàn + tiền đang luân chuyển trong luồng đơn, chưa về ví.

Nguồn (đều là số thật hoặc công thức từ số thật, xem docs/business/cashflow-pnl.md → Dòng tiền tổng):
- Shopee: số dư = current_balance giao dịch ví cuối; chưa về ví = payment/get_income_detail (Pending).
- TikTok: số dư = tổng SETTLE sau lần WITHDRAW gần nhất (TikTok rút đúng tổng đó mỗi tuần); chưa về ví =
  finance/orders/unsettled (est_settlement_amount).
- Lazada: số dư = dòng giao dịch "Not Paid" (đã ghi nhận, chờ kỳ trả); chưa về ví = đơn chưa có giao dịch nào,
  ước tính trước phí (escrow_amount của đơn) — đánh dấu estimated.
"""
from __future__ import annotations

from datetime import datetime

STAGES = ("wallet", "withdrawing", "delivered", "shipping", "to_ship", "dispute", "other")
STAGE_LABEL = {
    "wallet": "Trong ví / số dư sàn",
    "withdrawing": "Đang chuyển về ngân hàng",
    "delivered": "Đã giao, chờ hoàn tất / đối soát",
    "shipping": "Đang vận chuyển",
    "to_ship": "Chờ lấy hàng / đóng gói",
    "dispute": "Trả hàng / hoàn tiền / tranh chấp",
    "other": "Khác (chưa khớp được đơn)",
}
IN_FLOW = ("delivered", "shipping", "to_ship", "dispute", "other")  # chưa về ví
FAILED = {"FAILED", "FAIL", "CANCELLED", "CANCELED", "REJECTED"}
DONE_WITHDRAW = {"SUCCESS", "COMPLETED", "PAID"}
RETURN_HINTS = ("RETURN", "REFUND", "TRẢ HÀNG", "HOÀN TIỀN", "DISPUTE", "TRANH CHẤP")


def stage_of(api_status: str, status: str, raw_status: str) -> str:
    """Giai đoạn của một khoản chưa về ví. Lý do sàn trả thắng trạng thái đơn trong DB."""
    a, raw = (api_status or "").upper(), (raw_status or "").lower()
    if any(h in a for h in RETURN_HINTS):
        return "dispute"
    if a == "ORDER_DELIVERED_AND_AWAITING_SETTLEMENT":
        return "delivered"
    if status == "RETURNED" or ("back" in raw or "return" in raw):
        return "dispute"
    if status in ("UNPAID", "TO_SHIP"):
        return "to_ship"
    if status == "SHIPPING":
        return "shipping"
    if status in ("DELIVERED", "COMPLETED"):
        return "delivered"
    if a == "WAITING_FOR_PACKAGE_DELIVERY":
        return "shipping"
    return "other"


def _key(r: dict):
    tid = str(r.get("transaction_id", ""))
    return (r["created_at"], int(tid) if tid.isdigit() else 0)


def wallet_position(platform: str, rows: list[dict]) -> list[dict]:
    """Tiền đang ở ví sàn từ wallet_transactions (rows: giao dịch gần đây của 1 sàn)."""
    rows = sorted((r for r in rows if (r.get("status") or "").upper() not in FAILED), key=_key)
    out = []
    # PAYOUT Lazada chưa trả đã nằm trong dòng Not Paid → không tính lại ở đây
    withdrawing = [r for r in rows if _is_withdraw(r) and r["transaction_type"] != "PAYOUT" and (r.get("status") or "").upper() not in DONE_WITHDRAW and r["amount"] < 0]
    if platform == "shopee":
        last = next((r for r in reversed(rows) if r.get("balance_after") is not None), None)
        if last:
            out.append({"stage": "wallet", "amount": last["balance_after"], "items": 0, "estimated": False,
                        "method": f"current_balance sau giao dịch ví cuối ({last['created_at']:%d/%m %H:%M})"})
    elif platform == "tiktok":
        last_w = max((i for i, r in enumerate(rows) if r["transaction_type"] == "WITHDRAW"), default=-1)
        after = [r for r in rows[last_w + 1:] if r["transaction_type"] == "SETTLE"]
        out.append({"stage": "wallet", "amount": sum(r["amount"] for r in after), "items": len(after), "estimated": True,
                    "method": "Tổng SETTLE sau lần WITHDRAW gần nhất (API không trả số dư; mỗi lần rút = tổng SETTLE kể từ lần trước)"})
    elif platform == "lazada":
        unpaid = [r for r in rows if r["transaction_type"] != "PAYOUT" and (r.get("status") or "").lower() == "not paid"]
        out.append({"stage": "wallet", "amount": sum(r["amount"] for r in unpaid), "items": len({r.get("order_id") for r in unpaid}),
                    "estimated": False, "method": "Tổng dòng giao dịch Not Paid (đã ghi nhận, chờ Lazada trả kỳ)"})
    if withdrawing:
        out.append({"stage": "withdrawing", "amount": -sum(r["amount"] for r in withdrawing), "items": len(withdrawing),
                    "estimated": False, "method": "Lệnh rút chưa hoàn tất (PROCESSING/PENDING)"})
    return out


def _is_withdraw(r: dict) -> bool:
    t = r.get("transaction_type") or ""
    return t.startswith("WITHDRAW") or t == "PAYOUT"


def money_overview(platforms: tuple[str, ...], positions: dict[str, list[dict]], pending: list[dict],
                   fetched: dict[str, datetime | None], now: datetime) -> dict:
    """positions: wallet_position theo sàn; pending: dòng pending_funds (đã có stage)."""
    cells: dict[tuple[str, str], dict] = {}

    def add(p, stage, amount, items, estimated, method=None):
        c = cells.setdefault((p, stage), {"platform": p, "stage": stage, "amount": 0.0, "items": 0, "estimated": False, "methods": []})
        c["amount"] += amount
        c["items"] += items
        c["estimated"] = c["estimated"] or estimated
        if method and method not in c["methods"]:
            c["methods"].append(method)

    for p in platforms:
        for x in positions.get(p, []):
            add(p, x["stage"], x["amount"], x["items"], x["estimated"], x["method"])
    for r in pending:
        if r["platform"] in platforms:
            add(r["platform"], r["stage"], r["amount"], 1, r["estimated"])

    by_platform = {p: {"total": 0.0, "in_flow": 0.0, "wallet": 0.0} for p in platforms}
    for (p, st), c in cells.items():
        c["amount"] = round(c["amount"])
        by_platform[p]["total"] += c["amount"]
        by_platform[p]["in_flow" if st in IN_FLOW else "wallet"] += c["amount"]
    total = sum(v["total"] for v in by_platform.values())
    matrix = [{"stage": st, "label": STAGE_LABEL[st], "in_flow": st in IN_FLOW,
               "total": sum(cells[(p, st)]["amount"] for p in platforms if (p, st) in cells),
               **{p: cells.get((p, st)) for p in platforms}}
              for st in STAGES if any((p, st) in cells for p in platforms)]
    items = sorted(({
        "platform": r["platform"], "order_id": r["order_id"], "stage": r["stage"], "stage_label": STAGE_LABEL[r["stage"]],
        "amount": r["amount"], "api_status": r["api_status"], "order_status": r["order_status"], "estimated": r["estimated"],
        "order_created_at": r["order_created_at"].isoformat() if r.get("order_created_at") else None,
        "age_days": round((now - r["order_created_at"]).total_seconds() / 86400, 1) if r.get("order_created_at") else None,
    } for r in pending if r["platform"] in platforms), key=lambda x: -(x["age_days"] or 0))
    return {
        "summary": {"total": round(total), "in_flow": round(sum(v["in_flow"] for v in by_platform.values())),
                    "wallet": round(sum(v["wallet"] for v in by_platform.values())),
                    "by_platform": {p: {k: round(v) for k, v in d.items()} for p, d in by_platform.items()}},
        "matrix": matrix,
        "items": items,
        "fetched_at": {p: fetched.get(p) for p in platforms},
    }
