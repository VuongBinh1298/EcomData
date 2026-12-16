"""Shopee Open Platform v2 (https://open.shopee.com/documents).

Sign = HMAC-SHA256(partner_key, partner_id + path + timestamp + access_token + shop_id), hex.
"""
from __future__ import annotations

import hashlib
import hmac
import time
from datetime import date, datetime, timedelta, timezone

from app.config import settings
from app.connectors.base import Connector, NormItem, NormOrder, NormSettlement
from app.connectors.http import make_client, raise_for_rate_limit, retrying

STATUS_MAP = {
    "UNPAID": "UNPAID", "READY_TO_SHIP": "TO_SHIP", "PROCESSED": "TO_SHIP", "RETRY_SHIP": "TO_SHIP",
    "SHIPPED": "SHIPPING", "TO_CONFIRM_RECEIVE": "DELIVERED", "COMPLETED": "COMPLETED",
    "IN_CANCEL": "CANCELLED", "CANCELLED": "CANCELLED", "TO_RETURN": "RETURNED",
}
MAX_WINDOW = timedelta(days=15)  # API limit for get_order_list
ADS_WINDOW_DAYS = 28  # get_all_cpc_ads_daily_performance: tối đa 1 tháng
WALLET_WINDOW = timedelta(days=14)  # get_wallet_transaction_list: khoảng phải < 15 ngày


def sign(partner_key: str, partner_id: int, path: str, ts: int, access_token: str = "", shop_id: int | str = "") -> str:
    base = f"{partner_id}{path}{ts}{access_token}{shop_id}"
    return hmac.new(partner_key.encode(), base.encode(), hashlib.sha256).hexdigest()


def _ts(v) -> datetime | None:
    return datetime.fromtimestamp(int(v), timezone.utc) if v else None


def wallet_row(t: dict) -> dict:
    """One get_wallet_transaction_list item → wallet_transactions row."""
    bal = t.get("current_balance")
    return {"transaction_id": str(t["transaction_id"]), "created_at": _ts(t["create_time"]),
            "transaction_type": t.get("transaction_type") or "", "tab_type": t.get("transaction_tab_type") or "",
            "money_flow": t.get("money_flow") or "", "status": t.get("status") or "",
            "amount": float(t.get("amount") or 0), "balance_after": float(bal) if bal is not None else None,
            "order_id": t.get("order_sn") or "", "description": (t.get("description") or "")[:255]}


class ShopeeConnector(Connector):
    platform = "shopee"
    source = "live"
    pending_source = "api"

    def __init__(self, access_token: str | None = None):
        self.pid = settings.shopee_partner_id
        self.key = settings.shopee_partner_key
        self.shop_id = settings.shopee_shop_id
        self.token = access_token or settings.shopee_access_token
        self.client = make_client(settings.shopee_base_url)

    @retrying
    async def _get(self, path: str, params: dict) -> dict:
        ts = int(time.time())
        common = {
            "partner_id": self.pid, "timestamp": ts, "access_token": self.token, "shop_id": self.shop_id,
            "sign": sign(self.key, self.pid, path, ts, self.token, self.shop_id),
        }
        resp = await self.client.get(path, params={**common, **params})
        raise_for_rate_limit(resp)
        data = resp.json()
        if data.get("error"):
            raise RuntimeError(f"Shopee {path}: {data.get('error')} {data.get('message')}")
        # vài endpoint (vd. shop/get_shop_info) trả dữ liệu ở top-level, không bọc trong "response"
        return data["response"] if "response" in data else data

    async def refresh(self, refresh_token: str) -> dict:
        path = "/api/v2/auth/access_token/get"
        ts = int(time.time())
        resp = await self.client.post(
            path,
            params={"partner_id": self.pid, "timestamp": ts, "sign": sign(self.key, self.pid, path, ts)},
            json={"refresh_token": refresh_token, "partner_id": self.pid, "shop_id": self.shop_id},
        )
        data = resp.json()
        if data.get("error") or not data.get("access_token"):
            raise RuntimeError(f"Shopee refresh token: {data.get('error')} {data.get('message')} "
                               "(cần uỷ quyền lại shop)")
        self.token = data["access_token"]
        return {"access_token": data["access_token"], "refresh_token": data["refresh_token"],
                "expires_in": data.get("expire_in", 14400)}

    async def _order_sns(self, since: datetime, until: datetime) -> list[str]:
        sns: list[str] = []
        start = since
        while start < until:
            end = min(start + MAX_WINDOW, until)
            cursor = ""
            while True:
                r = await self._get("/api/v2/order/get_order_list", {
                    "time_range_field": "update_time", "time_from": int(start.timestamp()),
                    "time_to": int(end.timestamp()), "page_size": 100, "cursor": cursor,
                })
                sns += [o["order_sn"] for o in r.get("order_list", [])]
                if not r.get("more"):
                    break
                cursor = r.get("next_cursor", "")
            start = end
        return sns

    async def fetch_orders(self, since: datetime, until: datetime) -> list[NormOrder]:
        sns = await self._order_sns(since, until)
        out = []
        for i in range(0, len(sns), 50):
            batch = sns[i:i + 50]
            r = await self._get("/api/v2/order/get_order_detail", {
                "order_sn_list": ",".join(batch),
                "response_optional_fields": "buyer_user_id,item_list,total_amount,pay_time",
            })
            for o in r.get("order_list", []):
                esc = await self._escrow(o["order_sn"])
                inc = esc.get("order_income", {})
                items = [
                    NormItem(n + 1, it.get("model_sku") or it.get("item_sku") or str(it["item_id"]),
                             it.get("item_name", ""), int(it.get("model_quantity_purchased", 1)),
                             float(it.get("model_discounted_price") or it.get("model_original_price") or 0))
                    for n, it in enumerate(o.get("item_list", []))
                ]
                raw = o.get("order_status", "")
                out.append(NormOrder(
                    platform="shopee", order_id=o["order_sn"], status=STATUS_MAP.get(raw, "TO_SHIP"),
                    raw_status=raw, created_at=_ts(o["create_time"]), updated_at=_ts(o["update_time"]),
                    buyer_id=str(o.get("buyer_user_id") or ""),
                    gross_amount=sum(x.quantity * x.unit_price for x in items),
                    seller_discount=float(inc.get("voucher_from_seller", 0)),
                    platform_discount=float(inc.get("voucher_from_shopee", 0)),
                    commission_fee=float(inc.get("commission_fee", 0)),
                    transaction_fee=float(inc.get("seller_transaction_fee", 0)),
                    service_fee=float(inc.get("service_fee", 0)),
                    shipping_fee_seller=float(inc.get("actual_shipping_fee", 0))
                    - float(inc.get("shopee_shipping_rebate", 0)) - float(inc.get("buyer_paid_shipping_fee", 0)),
                    escrow_amount=float(inc.get("escrow_amount", 0)),
                    items=items,
                ))
        return out

    async def _escrow(self, order_sn: str) -> dict:
        try:
            return await self._get("/api/v2/payment/get_escrow_detail", {"order_sn": order_sn})
        except RuntimeError:
            return {}

    async def _wallet_list(self, since: datetime, until: datetime) -> list[dict]:
        """Raw get_wallet_transaction_list rows in [since, until)."""
        out = []
        start = since
        while start < until:  # wallet API từ chối khoảng >= 15 ngày ("time period too large")
            end = min(start + WALLET_WINDOW, until)
            page = 1  # page_no bắt đầu từ 1 (0 trả trùng trang 1)
            while True:
                r = await self._get("/api/v2/payment/get_wallet_transaction_list", {
                    "page_no": page, "page_size": 100,
                    "create_time_from": int(start.timestamp()), "create_time_to": int(end.timestamp()),
                })
                out += r.get("transaction_list", [])
                if not r.get("more"):
                    break
                page += 1
            start = end
        return out

    async def fetch_settlements(self, since: datetime, until: datetime) -> list[NormSettlement]:
        return [NormSettlement("shopee", t["order_sn"], float(t["amount"]), _ts(t["create_time"]))
                for t in await self._wallet_list(since, until) if t.get("order_sn")]

    async def fetch_wallet(self, since: datetime, until: datetime) -> list[dict]:
        return [wallet_row(t) for t in await self._wallet_list(since, until) if t.get("transaction_id")]


    async def fetch_pending(self) -> list[dict]:
        """get_income_detail income_status=2 (Pending): đơn chưa giải ngân; tổng = get_income_overview.pending_amount."""
        out, cursor = [], ""
        while True:
            r = await self._get("/api/v2/payment/get_income_detail", {"income_status": 2, "page_size": 100, "cursor": cursor})
            out += [{"ref_id": x["order_sn"], "order_id": x["order_sn"], "amount": float(x.get("estimated_escrow_amount") or 0),
                     "api_status": x.get("status") or ""} for x in r.get("list", []) if x.get("order_sn")]
            nxt = r.get("next_cursor") or ""
            if not r.get("more") or not nxt or nxt == cursor:
                break
            cursor = nxt
        return out

    # ---- enrichment: Ads API daily performance + listing snapshot (unverified against production) ----
    async def fetch_ads(self, start: date, end: date) -> list[dict]:
        out, a = [], start
        while a <= end:  # API: khoảng ngày tối đa 1 tháng
            b = min(a + timedelta(days=ADS_WINDOW_DAYS - 1), end)
            r = await self._get("/api/v2/ads/get_all_cpc_ads_daily_performance",
                                {"start_date": a.strftime("%d-%m-%Y"), "end_date": b.strftime("%d-%m-%Y")})
            rows = r if isinstance(r, list) else r.get("daily_performance", r.get("list", []))
            out += [{"day": datetime.strptime(x["date"], "%d-%m-%Y").date(), "amount": float(x.get("expense", 0)),
                     "attributed_gmv": float(x.get("broad_gmv", 0)), "impressions": float(x.get("impression", 0)),
                     "clicks": float(x.get("clicks", 0))} for x in rows]
            a = b + timedelta(days=1)
        return out

    async def fetch_products(self) -> list[dict]:
        ids, offset = [], 0
        while True:
            r = await self._get("/api/v2/product/get_item_list", {"offset": offset, "page_size": 100, "item_status": "NORMAL"})
            ids += [i["item_id"] for i in r.get("item", [])]
            if not r.get("has_next_page"):
                break
            offset = r.get("next_offset", offset + 100)
        out = []
        for k in range(0, len(ids), 50):
            chunk = ",".join(map(str, ids[k:k + 50]))
            base = {i["item_id"]: i for i in (await self._get("/api/v2/product/get_item_base_info", {"item_id_list": chunk})).get("item_list", [])}
            extra = {i["item_id"]: i for i in (await self._get("/api/v2/product/get_item_extra_info", {"item_id_list": chunk})).get("item_list", [])}
            for iid, b in base.items():
                e = extra.get(iid, {})
                price = (b.get("price_info") or [{}])[0].get("current_price")
                stock = (b.get("stock_info_v2") or {}).get("summary_info", {}).get("total_available_stock")
                out.append({"sku": b.get("item_sku") or str(iid), "name": b.get("item_name", ""), "price": price,
                            "stock": stock, "views_30d": e.get("views"), "rating": e.get("rating_star")})
        return out

    async def aclose(self):
        await self.client.aclose()
