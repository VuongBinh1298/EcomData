from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class NormItem:
    line_no: int
    sku: str
    product_name: str
    quantity: int
    unit_price: float


@dataclass
class NormOrder:
    platform: str
    order_id: str
    status: str
    raw_status: str
    created_at: datetime
    updated_at: datetime
    buyer_id: str | None = None
    delivered_at: datetime | None = None
    gross_amount: float = 0
    seller_discount: float = 0
    platform_discount: float = 0
    commission_fee: float = 0
    transaction_fee: float = 0
    service_fee: float = 0
    shipping_fee_seller: float = 0
    buyer_shipping_fee: float = 0
    escrow_amount: float = 0
    currency: str = "VND"
    items: list[NormItem] = field(default_factory=list)


@dataclass
class NormSettlement:
    platform: str
    order_id: str
    amount: float
    settled_at: datetime
    # optional actual fees from the finance API; when set, the order's fee columns are overwritten
    fees: dict | None = None


class Connector(ABC):
    platform: str
    source: str  # mock | live

    @abstractmethod
    async def fetch_orders(self, since: datetime, until: datetime) -> list[NormOrder]:
        """Orders whose last update falls in [since, until)."""

    @abstractmethod
    async def fetch_settlements(self, since: datetime, until: datetime) -> list[NormSettlement]:
        """Settlements credited to the wallet in [since, until)."""

    # ---- optional enrichment feeds (return [] when the platform API has no such data) ----
    async def fetch_traffic(self, start: date, end: date) -> list[dict]:
        """Daily funnel rows: {day, source, gmv, impressions, page_views, visitors, buyers}."""
        return []

    async def fetch_products(self) -> list[dict]:
        """Listing snapshot rows: {sku, name, price, stock, views_30d, rating}."""
        return []

    async def fetch_ads(self, start: date, end: date) -> list[dict]:
        """Daily ad rows: {day, amount, attributed_gmv, impressions, clicks}."""
        return []

    async def aclose(self) -> None:
        pass
