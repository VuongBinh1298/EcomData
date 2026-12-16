from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Boolean, Date, DateTime, Float, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# Normalized order statuses shared by all platforms
STATUSES = ("UNPAID", "TO_SHIP", "SHIPPING", "DELIVERED", "COMPLETED", "CANCELLED", "RETURNED")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        UniqueConstraint("platform", "order_id"),
        Index("ix_orders_created", "created_at"),
        Index("ix_orders_status", "status"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    order_id: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16))
    raw_status: Mapped[str] = mapped_column(String(48))
    buyer_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    gross_amount: Mapped[float] = mapped_column(Float, default=0)        # sum(qty*unit_price)
    seller_discount: Mapped[float] = mapped_column(Float, default=0)     # voucher do shop chiu
    platform_discount: Mapped[float] = mapped_column(Float, default=0)   # voucher do san chiu
    commission_fee: Mapped[float] = mapped_column(Float, default=0)
    transaction_fee: Mapped[float] = mapped_column(Float, default=0)
    service_fee: Mapped[float] = mapped_column(Float, default=0)
    shipping_fee_seller: Mapped[float] = mapped_column(Float, default=0)
    buyer_shipping_fee: Mapped[float] = mapped_column(Float, default=0)  # phí ship người mua trả (payment.shipping_fee)
    escrow_amount: Mapped[float] = mapped_column(Float, default=0)       # tien du kien ve vi
    currency: Mapped[str] = mapped_column(String(8), default="VND")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (UniqueConstraint("platform", "order_id", "line_no"), Index("ix_items_sku", "sku"))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    order_id: Mapped[str] = mapped_column(String(64))
    line_no: Mapped[int] = mapped_column(Integer)
    sku: Mapped[str] = mapped_column(String(64))
    product_name: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[float] = mapped_column(Float)


class Settlement(Base):
    """Tien thuc te da ve vi, gom theo don."""

    __tablename__ = "settlements"
    __table_args__ = (UniqueConstraint("platform", "order_id"), Index("ix_settle_at", "settled_at"))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    order_id: Mapped[str] = mapped_column(String(64))
    amount: Mapped[float] = mapped_column(Float)
    settled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fees: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # actual fee breakdown from finance API


class WalletTransaction(Base):
    """Mọi giao dịch ví sàn (tiền vào/ra, rút tiền), đúng như API ví trả về. Hiện chỉ Shopee."""

    __tablename__ = "wallet_transactions"
    __table_args__ = (UniqueConstraint("platform", "transaction_id"), Index("ix_wallet_at", "platform", "created_at"))
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    transaction_id: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    transaction_type: Mapped[str] = mapped_column(String(64), default="")
    tab_type: Mapped[str] = mapped_column(String(64), default="")       # nhóm như tab trên Seller Center
    money_flow: Mapped[str] = mapped_column(String(16), default="")     # MONEY_IN / MONEY_OUT
    status: Mapped[str] = mapped_column(String(32), default="")
    amount: Mapped[float] = mapped_column(Float, default=0)             # có dấu: tiền ra là số âm
    balance_after: Mapped[float | None] = mapped_column(Float)          # current_balance sau giao dịch
    order_id: Mapped[str] = mapped_column(String(64), default="")
    description: Mapped[str] = mapped_column(String(255), default="")


class PendingFund(Base):
    """Ảnh chụp tiền đang nằm trong luồng đơn, chưa về ví (thay toàn bộ theo sàn mỗi lượt sync)."""

    __tablename__ = "pending_funds"
    __table_args__ = (Index("ix_pending_platform", "platform"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    ref_id: Mapped[str] = mapped_column(String(64))                     # id giao dịch của sàn hoặc order_id
    order_id: Mapped[str] = mapped_column(String(64), default="")
    stage: Mapped[str] = mapped_column(String(16))                      # to_ship / shipping / delivered / dispute / other
    amount: Mapped[float] = mapped_column(Float, default=0)
    api_status: Mapped[str] = mapped_column(String(128), default="")    # trạng thái / lý do sàn trả
    order_status: Mapped[str] = mapped_column(String(48), default="")
    order_created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estimated: Mapped[bool] = mapped_column(Boolean, default=False)     # True = tự ước tính từ đơn (không phải số sàn trả)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MoneyDaily(Base):
    """Tổng tiền theo giai đoạn, chốt mỗi ngày (giá trị lượt sync cuối ngày) để xem xu hướng."""

    __tablename__ = "money_daily"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), primary_key=True)
    stage: Mapped[str] = mapped_column(String(16), primary_key=True)
    amount: Mapped[float] = mapped_column(Float, default=0)
    items: Mapped[int] = mapped_column(Integer, default=0)


class ProductCost(Base):
    __tablename__ = "product_costs"
    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    cost_price: Mapped[float] = mapped_column(Float, default=0)


class ProductCostAlias(Base):
    """Mã nội bộ cũ (seller_sku trước tháng 12) → barcode. Chỉ dùng cho đơn trước BARCODE_CUTOVER."""
    __tablename__ = "product_cost_alias"
    alias_sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    sku: Mapped[str] = mapped_column(String(64))  # barcode trong product_costs


class AdSpend(Base):
    __tablename__ = "ad_spend"
    __table_args__ = (UniqueConstraint("day", "platform"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    platform: Mapped[str] = mapped_column(String(16))
    amount: Mapped[float] = mapped_column(Float)
    # revenue the ad platform attributes to ads (GMV Max gross_revenue, Shopee broad_gmv...)
    attributed_gmv: Mapped[float | None] = mapped_column(Float)
    gmvmax_cost: Mapped[float | None] = mapped_column(Float)  # phần GMV Max trong amount (để tính ROAS GMV Max)
    impressions: Mapped[float | None] = mapped_column(Float)
    clicks: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(16), default="manual")  # manual | api | mock | import


class Credential(Base):
    """OAuth token da refresh, luu lai de khong mat khi restart."""

    __tablename__ = "credentials"
    platform: Mapped[str] = mapped_column(String(16), primary_key=True)
    access_token: Mapped[str] = mapped_column(Text, default="")
    refresh_token: Mapped[str] = mapped_column(Text, default="")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra: Mapped[dict] = mapped_column(JSON, default=dict)


class SyncLog(Base):
    __tablename__ = "sync_logs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16), index=True)
    source: Mapped[str] = mapped_column(String(8))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), default="running")
    window_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    window_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    orders_upserted: Mapped[int] = mapped_column(Integer, default=0)
    settlements_upserted: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(128), default="")
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="seller")  # admin | seller
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AppSetting(Base):
    """Runtime configuration editable by admin; secret values are Fernet-encrypted."""

    __tablename__ = "app_settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[str | None] = mapped_column(String(64))


class TargetPlan(Base):
    __tablename__ = "target_plans"
    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # YYYY-MM
    data: Mapped[dict] = mapped_column(JSON)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrafficDaily(Base):
    """Shop funnel per day and traffic source (TikTok: LIVE / VIDEO / PRODUCT_CARD; others: ALL)."""

    __tablename__ = "traffic_daily"
    __table_args__ = (UniqueConstraint("platform", "day", "source"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    platform: Mapped[str] = mapped_column(String(16))
    day: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(24))
    gmv: Mapped[float] = mapped_column(Float, default=0)
    impressions: Mapped[float] = mapped_column(Float, default=0)
    page_views: Mapped[float] = mapped_column(Float, default=0)
    visitors: Mapped[float] = mapped_column(Float, default=0)
    buyers: Mapped[float] = mapped_column(Float, default=0)


class ProductSnapshot(Base):
    """Latest listing state per platform SKU: price, stock, views, rating."""

    __tablename__ = "product_snapshot"
    platform: Mapped[str] = mapped_column(String(16), primary_key=True)
    sku: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), default="")
    price: Mapped[float | None] = mapped_column(Float)
    stock: Mapped[float | None] = mapped_column(Float)
    views_30d: Mapped[float | None] = mapped_column(Float)
    rating: Mapped[float | None] = mapped_column(Float)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MarketSignal(Base):
    """External market data: trending hashtags, platform benchmarks, ad-platform recommendations."""

    __tablename__ = "market_signals"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(255), default="")
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AdsEvent(Base):
    """Nhật ký theo dõi ads: kind=alert (cảnh báo giảm bất thường, tối đa 1 lần/24h cho mỗi luật) hoặc kind=report (báo cáo 2 ngày/lần)."""

    __tablename__ = "ads_events"
    __table_args__ = (Index("ix_ads_events_kind_created", "kind", "created_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    kind: Mapped[str] = mapped_column(String(16))
    channel: Mapped[str] = mapped_column(String(24))
    key: Mapped[str] = mapped_column(String(64))
    level: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(255))
    detail: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))


class AdPerfDaily(Base):
    """Hiệu quả ads theo ngày × channel × campaign × ad (video). ad_id = '' với dòng cấp campaign (GMV Max)."""

    __tablename__ = "ad_perf_daily"
    __table_args__ = (UniqueConstraint("day", "channel", "campaign_id", "ad_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    channel: Mapped[str] = mapped_column(String(16))          # gmvmax | basic
    campaign_id: Mapped[str] = mapped_column(String(32))
    campaign_name: Mapped[str] = mapped_column(String(255), default="")
    ad_id: Mapped[str] = mapped_column(String(32), default="")
    ad_name: Mapped[str] = mapped_column(String(255), default="")
    spend: Mapped[float] = mapped_column(Float, default=0)
    revenue: Mapped[float] = mapped_column(Float, default=0)   # gross_revenue (GMV Max)
    orders: Mapped[float] = mapped_column(Float, default=0)
    impressions: Mapped[float] = mapped_column(Float, default=0)
    clicks: Mapped[float] = mapped_column(Float, default=0)
    conversions: Mapped[float] = mapped_column(Float, default=0)
    video_views: Mapped[float] = mapped_column(Float, default=0)   # video_play_actions
    video_2s: Mapped[float] = mapped_column(Float, default=0)
    video_6s: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(16), default="api")


class GmvmaxVideo(Base):
    """Hiệu quả GMV Max theo video (item_id) trong một cửa sổ ngày, từ gmv_max/report (cấp item_id). Số liệu tích luỹ, không theo ngày."""

    __tablename__ = "gmvmax_video"
    __table_args__ = (UniqueConstraint("window_start", "window_end", "campaign_id", "item_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    window_start: Mapped[date] = mapped_column(Date)
    window_end: Mapped[date] = mapped_column(Date)
    campaign_id: Mapped[str] = mapped_column(String(32))
    item_id: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(512), default="")
    creator: Mapped[str] = mapped_column(String(128), default="")
    content_type: Mapped[str] = mapped_column(String(24), default="")      # VIDEO | PRODUCT_CARD
    delivery_status: Mapped[str] = mapped_column(String(32), default="")
    cost: Mapped[float] = mapped_column(Float, default=0)
    orders: Mapped[float] = mapped_column(Float, default=0)
    gross_revenue: Mapped[float] = mapped_column(Float, default=0)
    roi: Mapped[float | None] = mapped_column(Float)
    cost_per_order: Mapped[float | None] = mapped_column(Float)
    product_impressions: Mapped[float] = mapped_column(Float, default=0)
    product_clicks: Mapped[float] = mapped_column(Float, default=0)
    product_click_rate: Mapped[float | None] = mapped_column(Float)   # phần trăm, như API trả
    ad_click_rate: Mapped[float | None] = mapped_column(Float)
    ad_conversion_rate: Mapped[float | None] = mapped_column(Float)
    view_2s_rate: Mapped[float | None] = mapped_column(Float)
    view_6s_rate: Mapped[float | None] = mapped_column(Float)
    view_p100_rate: Mapped[float | None] = mapped_column(Float)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GmvmaxVideoDaily(Base):
    """Video GMV Max theo NGÀY (item_id × stat_time_day) từ gmv_max/report. Lưu vĩnh viễn, không theo cửa sổ lăn."""

    __tablename__ = "gmvmax_video_daily"
    __table_args__ = (UniqueConstraint("day", "campaign_id", "item_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    campaign_id: Mapped[str] = mapped_column(String(32))
    item_id: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(512), default="")   # API để trống ở bản theo ngày → giữ tiêu đề đã có
    creator: Mapped[str] = mapped_column(String(128), default="")
    content_type: Mapped[str] = mapped_column(String(24), default="")
    delivery_status: Mapped[str] = mapped_column(String(32), default="")
    cost: Mapped[float] = mapped_column(Float, default=0)
    orders: Mapped[float] = mapped_column(Float, default=0)
    gross_revenue: Mapped[float] = mapped_column(Float, default=0)
    roi: Mapped[float | None] = mapped_column(Float)
    cost_per_order: Mapped[float | None] = mapped_column(Float)
    product_impressions: Mapped[float] = mapped_column(Float, default=0)
    product_clicks: Mapped[float] = mapped_column(Float, default=0)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AdChangeEvent(Base):
    """Mốc điều chỉnh ads do người dùng ghi (đổi ngân sách, tắt video…). Dùng để so trước/sau."""

    __tablename__ = "ad_change_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    day: Mapped[date] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(255))
    created_by: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
