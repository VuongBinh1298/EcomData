"""TikTok Shop Open API 202309 (https://partner.tiktokshop.com/docv2).

Sign: sort query params (excluding sign, access_token), concat key+value, prefix with path,
append raw body for non-multipart requests, wrap with app_secret on both ends,
HMAC-SHA256(app_secret, ...) hex.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from datetime import date, datetime, timedelta, timezone

from app.config import settings
from app.connectors.base import Connector, NormItem, NormOrder, NormSettlement
from app.connectors.http import make_client, raise_for_rate_limit, retrying

STATUS_MAP = {
    "UNPAID": "UNPAID", "ON_HOLD": "TO_SHIP", "AWAITING_SHIPMENT": "TO_SHIP",
    "PARTIALLY_SHIPPING": "SHIPPING", "AWAITING_COLLECTION": "TO_SHIP", "IN_TRANSIT": "SHIPPING",
    "DELIVERED": "DELIVERED", "COMPLETED": "COMPLETED", "CANCELLED": "CANCELLED",
}


def sign(app_secret: str, path: str, params: dict, body: str = "") -> str:
    keys = sorted(k for k in params if k not in ("sign", "access_token"))
    base = path + "".join(f"{k}{params[k]}" for k in keys) + body
    wrapped = f"{app_secret}{base}{app_secret}"
    return hmac.new(app_secret.encode(), wrapped.encode(), hashlib.sha256).hexdigest()


def _ts(v) -> datetime | None:
    return datetime.fromtimestamp(int(v), timezone.utc) if v else None


def _f(v) -> float:
    try:
        return float(v or 0)
    except (TypeError, ValueError):
        return 0.0


WALLET_TYPES = "WITHDRAW,SETTLE,TRANSFER,REVERSE"
WALLET_IN = {"SETTLE", "REVERSE"}  # SETTLE = tiền đối soát vào số dư; REVERSE = lệnh rút bị hoàn (chưa gặp trên shop thật)


def wallet_row(w: dict) -> dict:
    """One /finance/202309/withdrawals item → wallet_transactions row. API trả amount dương; tiền ra ghi số âm."""
    t = (w.get("type") or "").upper()
    flow = "MONEY_IN" if t in WALLET_IN else "MONEY_OUT"
    amt = abs(_f(w.get("amount")))
    return {"transaction_id": str(w["id"]), "created_at": _ts(w.get("create_time")), "transaction_type": t,
            "tab_type": "", "money_flow": flow, "status": w.get("status") or "",
            "amount": amt if flow == "MONEY_IN" else -amt, "balance_after": None, "order_id": "", "description": ""}


class TikTokConnector(Connector):
    platform = "tiktok"
    source = "live"
    wallet_overlap_days = 7  # lệnh rút PROCESSING → SUCCESS sau vài ngày
    pending_source = "api"

    def __init__(self, access_token: str | None = None):
        self.key = settings.tiktok_app_key
        self.secret = settings.tiktok_app_secret
        self.token = access_token or settings.tiktok_access_token
        self.cipher = settings.tiktok_shop_cipher
        self.client = make_client(settings.tiktok_base_url)

    @retrying
    async def _call(self, method: str, path: str, query: dict | None = None, body: dict | None = None) -> dict:
        q = {"app_key": self.key, "timestamp": str(int(time.time())),
             **({"shop_cipher": self.cipher} if self.cipher else {}),
             **{k: str(v) for k, v in (query or {}).items()}}
        raw = json.dumps(body, separators=(",", ":")) if body is not None else ""
        q["sign"] = sign(self.secret, path, q, raw)
        resp = await self.client.request(
            method, path, params=q, content=raw or None,
            headers={"x-tts-access-token": self.token, "content-type": "application/json"},
        )
        raise_for_rate_limit(resp)
        data = resp.json()
        if data.get("code") != 0:
            raise RuntimeError(f"TikTok {path}: {data.get('code')} {data.get('message')}")
        return data.get("data", {})

    async def refresh(self, refresh_token: str) -> dict:
        resp = await self.client.get("https://auth.tiktok-shops.com/api/v2/token/refresh", params={
            "app_key": self.key, "app_secret": self.secret, "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        })
        d = resp.json()["data"]
        self.token = d["access_token"]
        return {"access_token": d["access_token"], "refresh_token": d["refresh_token"],
                "expires_at": d.get("access_token_expire_in")}

    async def fetch_orders(self, since: datetime, until: datetime) -> list[NormOrder]:
        out, token = [], ""
        while True:
            q = {"page_size": 100, "sort_field": "update_time", "sort_order": "ASC"}
            if token:
                q["page_token"] = token
            d = await self._call("POST", "/order/202309/orders/search", q, {
                "update_time_ge": int(since.timestamp()), "update_time_lt": int(until.timestamp()),
            })
            for o in d.get("orders", []):
                pay = o.get("payment", {})
                items = [
                    NormItem(n + 1, it.get("seller_sku") or it.get("sku_id", ""), it.get("product_name", ""),
                             1, _f(it.get("original_price")))
                    for n, it in enumerate(o.get("line_items", []))
                ]
                raw = o.get("status", "")
                status = STATUS_MAP.get(raw, "TO_SHIP")
                if raw == "CANCELLED" and o.get("cancel_reason", "").lower().startswith("return"):
                    status = "RETURNED"
                out.append(NormOrder(
                    platform="tiktok", order_id=o["id"], status=status, raw_status=raw,
                    created_at=_ts(o["create_time"]), updated_at=_ts(o["update_time"]),
                    delivered_at=_ts(o.get("delivery_time")), buyer_id=o.get("user_id"),
                    gross_amount=_f(pay.get("original_total_product_price")),
                    seller_discount=_f(pay.get("seller_discount")),
                    platform_discount=_f(pay.get("platform_discount")),
                    buyer_shipping_fee=_f(pay.get("shipping_fee")),
                    escrow_amount=_f(pay.get("sub_total")),  # refined by statement transactions
                    currency=pay.get("currency", "VND"), items=items,
                ))
            token = d.get("next_page_token", "")
            if not token:
                break
        return out

    async def fetch_settlements(self, since: datetime, until: datetime) -> list[NormSettlement]:
        out, token = [], ""
        while True:
            q = {"statement_time_ge": int(since.timestamp()), "statement_time_lt": int(until.timestamp()),
                 "page_size": 100, "sort_field": "statement_time"}
            if token:
                q["page_token"] = token
            d = await self._call("GET", "/finance/202309/statements", q)
            for st in d.get("statements", []):
                tx_token = ""
                while True:
                    tq = {"page_size": 100, "sort_field": "order_create_time"}
                    if tx_token:
                        tq["page_token"] = tx_token
                    tx = await self._call("GET", f"/finance/202309/statements/{st['id']}/statement_transactions", tq)
                    for t in tx.get("statement_transactions", []):
                        if not t.get("order_id"):
                            continue
                        out.append(NormSettlement("tiktok", t["order_id"], _f(t.get("settlement_amount")),
                                                  _ts(st["statement_time"]), fees=self._fees(t)))
                    tx_token = tx.get("next_page_token", "")
                    if not tx_token:
                        break
            token = d.get("next_page_token", "")
            if not token:
                break
        return out

    async def fetch_wallet(self, since: datetime, until: datetime) -> list[dict]:
        out, token = [], ""
        while True:
            q = {"types": WALLET_TYPES, "create_time_ge": int(since.timestamp()), "create_time_lt": int(until.timestamp()),
                 "page_size": 100}
            if token:
                q["page_token"] = token
            d = await self._call("GET", "/finance/202309/withdrawals", q)
            out += [wallet_row(w) for w in d.get("withdrawals", []) if w.get("id")]
            token = d.get("next_page_token", "")
            if not token:
                break
        return out

    async def fetch_pending(self) -> list[dict]:
        """finance/202507/orders/unsettled: giao dịch đơn chưa đối soát, kèm est_settlement_amount và unsettled_reason."""
        out, token = [], ""
        while True:
            q = {"page_size": 100, "sort_field": "order_create_time"}
            if token:
                q["page_token"] = token
            d = await self._call("GET", "/finance/202507/orders/unsettled", q)
            out += [{"ref_id": str(t["id"]), "order_id": str(t.get("order_id") or ""), "amount": _f(t.get("est_settlement_amount")),
                     "api_status": t.get("unsettled_reason") or t.get("status") or ""} for t in d.get("transactions", []) if t.get("id")]
            token = d.get("next_page_token", "")
            if not token:
                break
        return out

    @staticmethod
    def _fees(t: dict) -> dict | None:
        """Map a statement transaction (API 202309 flat fields) to positive seller-side fee amounts."""
        if "platform_commission_amount" not in t and "fee_amount" not in t:
            return None  # e.g. adjustment rows without order fees: keep order fees as-is
        commission = -_f(t.get("platform_commission_amount"))
        transaction = -_f(t.get("transaction_fee_amount"))
        total = -_f(t.get("fee_amount"))
        shipping = -_f(t.get("shipping_cost_amount"))
        service = total - commission - transaction  # remaining platform fees (referral, service, ...)
        if "gross_sales_amount" in t and _f(t.get("gross_sales_amount")) == 0:
            # đơn không có doanh thu (gửi hàng mẫu KOC): fee_amount chính là phí ship/COD, đã ghi ở shipping
            service -= shipping
        return {"commission_fee": commission, "transaction_fee": transaction, "service_fee": service,
                "shipping_fee_seller": shipping,
                "escrow_amount": _f(t.get("settlement_amount"))}


    # ---- enrichment: Analytics API (shop funnel by content type) + product listings (price/stock) ----
    async def fetch_traffic(self, start: date, end: date) -> list[dict]:
        d = await self._call("GET", "/analytics/202405/shop/performance", {
            "start_date_ge": start.isoformat(), "end_date_lt": (end + timedelta(days=1)).isoformat(),
            "granularity": "1D", "currency": "LOCAL"})
        out = []
        for iv in d.get("performance", {}).get("intervals", []):
            day = date.fromisoformat(iv["start_date"])
            by: dict[str, dict] = {}
            for field, key in (("gmv_breakdowns", "gmv"), ("product_impression_breakdowns", "impressions"),
                               ("product_page_view_breakdowns", "page_views"),
                               ("avg_product_page_visitor_breakdowns", "visitors"), ("buyer_breakdowns", "buyers")):
                for b in iv.get(field) or []:
                    by.setdefault(b["type"], {"day": day, "source": b["type"]})[key] = _f(b.get("amount"))
            out += list(by.values())
        return out

    async def fetch_products(self) -> list[dict]:
        out, token = [], ""
        while True:
            q = {"page_size": 100, **({"page_token": token} if token else {})}
            d = await self._call("POST", "/product/202502/products/search", q, {"status": "ACTIVATE"})
            for prod in d.get("products", []):
                for sku in prod.get("skus", []):
                    out.append({"sku": sku.get("seller_sku") or sku.get("id"), "name": prod.get("title", ""),
                                "price": _f((sku.get("price") or {}).get("sale_price")),
                                "stock": sum(_f(i.get("quantity")) for i in sku.get("inventory") or [])})
            token = d.get("next_page_token", "")
            if not token:
                break
        return out

    async def aclose(self):
        await self.client.aclose()
