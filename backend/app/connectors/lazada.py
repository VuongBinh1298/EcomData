"""Lazada Open Platform (https://open.lazada.com).

Sign = HMAC-SHA256(app_secret, api_path + concat(sorted key+value)), uppercase hex.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections import defaultdict
from datetime import datetime

from app.config import settings
from app.connectors.base import Connector, NormItem, NormOrder, NormSettlement
from app.connectors.http import make_client, raise_for_rate_limit, retrying

STATUS_MAP = {
    "unpaid": "UNPAID", "pending": "TO_SHIP", "packed": "TO_SHIP", "ready_to_ship": "TO_SHIP",
    "repacked": "TO_SHIP", "shipped": "SHIPPING", "delivered": "DELIVERED", "confirmed": "COMPLETED",
    "canceled": "CANCELLED", "failed": "CANCELLED", "returned": "RETURNED", "shipped_back": "RETURNED",
}
FEE_COMMISSION = ("Commission",)
FEE_TRANSACTION = ("Payment Fee",)
FINANCE_PAGE = 500  # max limit của /finance/transaction/details/get


def sign(app_secret: str, path: str, params: dict) -> str:
    base = path + "".join(f"{k}{params[k]}" for k in sorted(params))
    return hmac.new(app_secret.encode(), base.encode(), hashlib.sha256).hexdigest().upper()


_DMY_FORMATS = ("%d %b %Y %H:%M:%S", "%d %b %Y %H:%M", "%d %b %Y")  # finance API: "11 Dec 2026"


def _dt(v: str | None) -> datetime | None:
    """Parse Lazada dates: orders "2026-12-11 10:20:30 +0700", finance "11 Dec 2026". Naive -> giờ VN."""
    if not v:
        return None
    v = str(v).strip()
    try:
        d = datetime.fromisoformat(v.replace(" +0700", "+07:00").replace(" ", "T", 1))
    except ValueError:
        for fmt in _DMY_FORMATS:
            try:
                d = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"Lazada: định dạng ngày không nhận ra: {v!r}")
    return d if d.tzinfo else d.replace(tzinfo=settings.tz)


class LazadaConnector(Connector):
    platform = "lazada"
    source = "live"

    def __init__(self, access_token: str | None = None):
        self.key = settings.lazada_app_key
        self.secret = settings.lazada_app_secret
        self.token = access_token or settings.lazada_access_token
        self.client = make_client(settings.lazada_base_url)

    @retrying
    async def _get(self, path: str, params: dict) -> dict:
        p = {"app_key": self.key, "timestamp": str(int(time.time() * 1000)), "sign_method": "sha256",
             "access_token": self.token, **{k: str(v) for k, v in params.items()}}
        p["sign"] = sign(self.secret, path, p)
        resp = await self.client.get(path, params=p)
        raise_for_rate_limit(resp)
        data = resp.json()
        if str(data.get("code", "0")) != "0":
            raise RuntimeError(f"Lazada {path}: {data.get('code')} {data.get('message')}")
        return data.get("data", {})

    async def refresh(self, refresh_token: str) -> dict:
        path = "/auth/token/refresh"
        p = {"app_key": self.key, "timestamp": str(int(time.time() * 1000)), "sign_method": "sha256",
             "refresh_token": refresh_token}
        p["sign"] = sign(self.secret, path, p)
        resp = await self.client.get("https://auth.lazada.com/rest" + path, params=p)
        data = resp.json()
        self.token = data["access_token"]
        return {"access_token": data["access_token"], "refresh_token": data["refresh_token"],
                "expires_in": data.get("expires_in", 604800)}

    async def fetch_orders(self, since: datetime, until: datetime) -> list[NormOrder]:
        orders, offset = [], 0
        while True:
            r = await self._get("/orders/get", {
                "update_after": since.isoformat(timespec="seconds"),
                "update_before": until.isoformat(timespec="seconds"),
                "sort_by": "updated_at", "sort_direction": "ASC", "offset": offset, "limit": 100,
            })
            batch = r.get("orders", [])
            orders += batch
            if len(batch) < 100:
                break
            offset += 100
        out = []
        for i in range(0, len(orders), 50):
            chunk = orders[i:i + 50]
            ids = [o["order_id"] for o in chunk]
            items_resp = await self._get("/orders/items/get", {"order_ids": json.dumps(ids)})
            items_by = {str(x["order_id"]): x.get("order_items", []) for x in items_resp or []}
            for o in chunk:
                oid = str(o["order_id"])
                raw = (o.get("statuses") or ["pending"])[0]
                items = [
                    NormItem(n + 1, it.get("sku") or it.get("shop_sku", ""), it.get("name", ""), 1,
                             float(it.get("item_price", 0)))
                    for n, it in enumerate(items_by.get(oid, []))
                ]
                gross = sum(x.unit_price for x in items)
                seller_disc = float(o.get("voucher_seller", 0) or 0)
                out.append(NormOrder(
                    platform="lazada", order_id=oid, status=STATUS_MAP.get(raw, "TO_SHIP"), raw_status=raw,
                    created_at=_dt(o["created_at"]), updated_at=_dt(o["updated_at"]),
                    buyer_id=str(o.get("customer_first_name", "")) or None,
                    gross_amount=gross, seller_discount=seller_disc,
                    platform_discount=float(o.get("voucher_platform", 0) or 0),
                    # fees are filled from finance transactions; escrow estimated until then
                    escrow_amount=gross - seller_disc,
                    items=items,
                ))
        return out

    async def fetch_settlements(self, since: datetime, until: datetime) -> list[NormSettlement]:
        rows, offset = [], 0
        while True:
            r = await self._get("/finance/transaction/details/get", {
                "start_time": since.strftime("%Y-%m-%d"), "end_time": until.strftime("%Y-%m-%d"),
                "limit": FINANCE_PAGE, "offset": offset,
            })
            batch = r if isinstance(r, list) else (r or {}).get("transactions", [])
            rows += batch
            if len(batch) < FINANCE_PAGE:
                break
            offset += FINANCE_PAGE
        totals: dict[str, float] = defaultdict(float)
        last: dict[str, datetime] = {}
        for t in rows:
            oid = str(t.get("order_no") or "")
            if not oid:
                continue
            totals[oid] += float(str(t.get("amount", "0")).replace(",", ""))
            last[oid] = _dt(t.get("transaction_date")) or until
        return [NormSettlement("lazada", k, v, last[k]) for k, v in totals.items()]

    async def aclose(self):
        await self.client.aclose()
