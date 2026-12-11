"""Deterministic simulated marketplace.

Each order follows a timeline (created -> shipped -> delivered -> completed/returned,
plus settlement) so incremental syncs see realistic status changes over time.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from app.config import settings
from app.connectors.base import Connector, NormItem, NormOrder, NormSettlement

# sku, name, price, cost, popularity weight, daily trend
CATALOG = [
    ("SP001", "Serum Vitamin C 30ml", 259_000, 95_000, 10, 0.004),
    ("SP002", "Kem chống nắng SPF50+", 189_000, 70_000, 14, 0.0),
    ("SP003", "Sữa rửa mặt dịu nhẹ 150ml", 129_000, 48_000, 12, 0.0),
    ("SP004", "Son kem lì", 99_000, 30_000, 16, 0.006),
    ("SP005", "Mặt nạ giấy (hộp 10)", 149_000, 60_000, 9, 0.0),
    ("SP006", "Nước tẩy trang 500ml", 219_000, 85_000, 2, 0.012),
    ("SP007", "Toner BHA 2%", 279_000, 110_000, 9, -0.0022),
    ("SP008", "Kem dưỡng ẩm ban đêm", 339_000, 140_000, 6, 0.002),
    ("SP009", "Combo quà tặng cao cấp", 599_000, 545_000, 3, 0.0),
    ("SP010", "Dầu gội thảo dược", 159_000, 62_000, 8, 0.0),
    ("SP011", "Xịt khoáng 150ml", 89_000, 76_000, 6, 0.0),
    ("SP012", "Bông tẩy trang 120 miếng", 29_000, 21_000, 11, 0.0),
]


@dataclass(frozen=True)
class PlatformProfile:
    prefix: str
    base_orders: float
    growth: float  # per-day multiplicative growth
    commission: float
    transaction: float
    service: float
    settle_days: int
    cancel_rate: float
    return_rate: float


PROFILES = {
    "tiktok": PlatformProfile("TT", 40, 0.004, 0.06, 0.03, 0.02, 8, 0.07, 0.04),
    "shopee": PlatformProfile("SP", 60, 0.001, 0.09, 0.04, 0.03, 5, 0.05, 0.02),
    "lazada": PlatformProfile("LZ", 22, -0.001, 0.08, 0.02, 0.0, 10, 0.08, 0.04),
}
LOCAL = settings.tz


def _seed(*parts) -> int:
    return int(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)


def _demand_factor(d: date) -> float:
    f = 1.0
    if d.day == d.month:  # double-day sales 9.9, 11.11, 12.12...
        f *= 3.2
    elif d.day == 25:  # payday
        f *= 1.5
    if d.weekday() >= 5:
        f *= 1.15
    return f


class MockConnector(Connector):
    source = "mock"

    def __init__(self, platform: str, anchor: date | None = None):
        self.platform = platform
        self.p = PROFILES[platform]
        # history starts here; growth is measured from it so numbers stay stable
        self.anchor = anchor or date(2026, 1, 1)
        self._cache: dict[date, list[tuple[NormOrder, NormSettlement | None]]] = {}

    # ---- generation -------------------------------------------------------
    def _day_orders(self, d: date) -> list[tuple[NormOrder, NormSettlement | None]]:
        if d in self._cache:
            return self._cache[d]
        p = self.p
        rng = random.Random(_seed(self.platform, d.isoformat()))
        age = (d - self.anchor).days
        mean = p.base_orders * _demand_factor(d) * (1 + p.growth) ** age
        n = max(0, int(rng.gauss(mean, mean * 0.15)))
        out = []
        for i in range(n):
            created = datetime.combine(d, time(0), LOCAL) + timedelta(
                seconds=int(rng.betavariate(2.5, 1.6) * 86399)
            )
            created = created.astimezone(timezone.utc)
            # items
            lines = []
            for ln in range(rng.choices([1, 2, 3], [70, 22, 8])[0]):
                weights = [w * max(0.1, 1 + tr * age) for *_, w, tr in CATALOG]
                sku, name, price, _cost, _, _ = rng.choices(CATALOG, weights)[0]
                if any(x.sku == sku for x in lines):
                    continue
                lines.append(NormItem(ln + 1, sku, name, rng.choices([1, 2, 3], [80, 15, 5])[0], price))
            gross = sum(x.quantity * x.unit_price for x in lines)
            seller_disc = round(gross * 0.1, -3) if rng.random() < 0.25 else 0
            platform_disc = round(gross * 0.05, -3) if rng.random() < 0.3 else 0
            base = gross - seller_disc
            commission = round(base * p.commission)
            transaction = round((base - platform_disc) * p.transaction)
            service = round(base * p.service)
            ship_seller = rng.choice([0, 0, 0, 5_000, 10_000, 15_000])
            escrow = base - commission - transaction - service - ship_seller

            r = rng.random()
            fate = "cancel" if r < p.cancel_rate else "return" if r < p.cancel_rate + p.return_rate else "ok"
            timeline = [(created, "TO_SHIP", "AWAITING_SHIPMENT")]
            delivered_at = None
            settlement = None
            if fate == "cancel":
                timeline.append((created + timedelta(hours=rng.uniform(1, 20)), "CANCELLED", "CANCELLED"))
            else:
                shipped = created + timedelta(hours=rng.uniform(12, 40))
                delivered_at = shipped + timedelta(hours=rng.uniform(30, 90))
                timeline += [(shipped, "SHIPPING", "IN_TRANSIT"), (delivered_at, "DELIVERED", "DELIVERED")]
                if fate == "return":
                    returned = delivered_at + timedelta(days=rng.uniform(1, 4))
                    timeline.append((returned, "RETURNED", "RETURN_REFUND"))
                    settlement = NormSettlement(
                        self.platform, "", -float(rng.choice([15_000, 22_000, 30_000])),
                        returned + timedelta(days=3),
                    )
                else:
                    timeline.append((delivered_at + timedelta(days=3), "COMPLETED", "COMPLETED"))
                    amount = escrow
                    if rng.random() < 0.02:  # occasional deduction -> reconciliation mismatch
                        amount -= rng.choice([5_000, 12_000, 25_000])
                    settle_at = delivered_at + timedelta(days=p.settle_days + rng.uniform(-1, 2))
                    if rng.random() > 0.006:  # ~0.6% never get paid out -> overdue alerts
                        settlement = NormSettlement(self.platform, "", float(amount), settle_at)
            oid = f"{p.prefix}{d:%y%m%d}{i:05d}"
            if settlement:
                settlement.order_id = oid
            order = NormOrder(
                platform=self.platform, order_id=oid, status="", raw_status="",
                created_at=created, updated_at=created,
                buyer_id=f"{p.prefix}B{int(rng.paretovariate(1.2) * 97) % 4000:04d}",
                gross_amount=gross, seller_discount=seller_disc, platform_discount=platform_disc,
                commission_fee=commission, transaction_fee=transaction, service_fee=service,
                shipping_fee_seller=ship_seller, escrow_amount=escrow, items=lines,
            )
            order._timeline = timeline  # type: ignore[attr-defined]
            order._delivered = delivered_at  # type: ignore[attr-defined]
            out.append((order, settlement))
        self._cache[d] = out
        return out

    @staticmethod
    def _state_at(order: NormOrder, now: datetime) -> NormOrder | None:
        events = [e for e in order._timeline if e[0] <= now]  # type: ignore[attr-defined]
        if not events:
            return None
        ts, status, raw = events[-1]
        delivered = order._delivered  # type: ignore[attr-defined]
        return NormOrder(**{
            **{k: v for k, v in order.__dict__.items() if not k.startswith("_")},
            "status": status, "raw_status": raw, "updated_at": ts,
            "delivered_at": delivered if delivered and delivered <= now else None,
        })

    def _days(self, since: datetime, until: datetime, lookback: int = 25):
        start = max(self.anchor, (since.astimezone(LOCAL) - timedelta(days=lookback)).date())
        end = until.astimezone(LOCAL).date()
        d = start
        while d <= end:
            yield d
            d += timedelta(days=1)

    # ---- Connector API ----------------------------------------------------
    async def fetch_orders(self, since: datetime, until: datetime) -> list[NormOrder]:
        out = []
        for d in self._days(since, until):
            for order, _ in self._day_orders(d):
                st = self._state_at(order, until)
                if st and since <= st.updated_at < until:
                    out.append(st)
        return out

    async def fetch_settlements(self, since: datetime, until: datetime) -> list[NormSettlement]:
        out = []
        for d in self._days(since, until, lookback=30):
            for _, s in self._day_orders(d):
                if s and since <= s.settled_at < until:
                    out.append(s)
        return out


# ---- enrichment feeds (deterministic, derived from the simulated orders) ----------------------------
# per-source share of GMV, conversion rate (buyers/visitors) and a slow daily drift of the share
TRAFFIC_MIX = {
    "tiktok": {"VIDEO": (0.60, 0.030, -0.0010), "LIVE": (0.10, 0.060, 0.0012), "PRODUCT_CARD": (0.30, 0.022, -0.0002)},
    "shopee": {"ALL": (1.0, 0.028, 0.0)},
    "lazada": {"ALL": (1.0, 0.017, 0.0)},
}
ADS_PROFILE = {"shopee": (0.06, 6.5), "lazada": (0.10, 3.1)}  # spend share of GMV, attributed ROAS
STOCK_DAYS = {"SP004": 6, "SP006": 9, "SP009": 160, "SP012": 75}  # notable days-of-cover, others ~30-45


def _day_gmv(conn: "MockConnector", d: date) -> tuple[float, int]:
    rows = conn._day_orders(d)
    return sum(o.gross_amount for o, _ in rows), len(rows)


async def _mock_traffic(self, start: date, end: date) -> list[dict]:
    out = []
    d = start
    while d <= end:
        gmv, orders = _day_gmv(self, d)
        k = (d - self.anchor).days
        mix = TRAFFIC_MIX[self.platform]
        shares = {s: max(0.02, sh + drift * k / 30) for s, (sh, _, drift) in mix.items()}
        tot = sum(shares.values())
        rnd = random.Random(_seed("traffic", self.platform, d))
        for s, (_, cvr, _) in mix.items():
            g = gmv * shares[s] / tot
            buyers = orders * shares[s] / tot
            visitors = buyers / (cvr * rnd.uniform(0.85, 1.15))
            pv = visitors * rnd.uniform(1.4, 1.8)
            out.append({"day": d, "source": s, "gmv": round(g), "buyers": round(buyers, 1), "visitors": round(visitors),
                        "page_views": round(pv), "impressions": round(pv * rnd.uniform(10, 16))})
        d += timedelta(days=1)
    return out


async def _mock_products(self) -> list[dict]:
    today = datetime.now(LOCAL).date()
    out = []
    for sku, name, price, _cost, pop, _trend in CATALOG:
        rnd = random.Random(_seed("stock", self.platform, sku))
        units = sum(i.quantity for day in range(1, 29) for o, _ in self._day_orders(today - timedelta(days=day))
                    for i in o.items if i.sku == sku) / 28
        cover = STOCK_DAYS.get(sku, rnd.randint(30, 45))
        out.append({"sku": sku, "name": name, "price": price, "stock": round(units * cover),
                    "views_30d": round(units * 30 / rnd.uniform(0.02, 0.05)), "rating": round(rnd.uniform(4.3, 4.9), 1)})
    return out


async def _mock_ads(self, start: date, end: date) -> list[dict]:
    if self.platform not in ADS_PROFILE:
        return []  # TikTok ad spend comes from the real ad account (import / Marketing API)
    share, roas = ADS_PROFILE[self.platform]
    out, d = [], start
    while d <= end:
        gmv, _ = _day_gmv(self, d)
        rnd = random.Random(_seed("ads", self.platform, d))
        spend = gmv * share * rnd.uniform(0.8, 1.2)
        out.append({"day": d, "amount": round(spend), "attributed_gmv": round(spend * roas * rnd.uniform(0.75, 1.25)),
                    "impressions": round(spend / 35), "clicks": round(spend / 1800)})
        d += timedelta(days=1)
    return out


MockConnector.fetch_traffic = _mock_traffic
MockConnector.fetch_products = _mock_products
MockConnector.fetch_ads = _mock_ads
