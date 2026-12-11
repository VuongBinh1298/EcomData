from zoneinfo import ZoneInfo

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    database_url: str = "postgresql+asyncpg://sales:sales@localhost:5432/sales"
    redis_url: str = "redis://localhost:6379/0"
    sync_interval_min: int = 10
    history_days: int = 180
    timezone: str = "Asia/Ho_Chi_Minh"
    app_secret_key: str = ""
    tiktok_ads_app_id: str = ""  # Marketing API app (business-api.tiktok.com), dùng cho OAuth
    tiktok_ads_app_secret: str = ""
    tiktok_ads_access_token: str = ""
    tiktok_ads_advertiser_id: str = ""
    tiktok_ads_store_id: str = ""
    target_net_margin_pct: float = 10.0  # strategy: desired net margin after ads
    session_days: int = 7

    # analysis thresholds (admin-editable at runtime)
    overdue_grace_days: int = 3
    mismatch_tolerance_pct: float = 1.0
    low_margin_pct: float = 8.0
    high_return_pct: float = 6.0
    max_cancel_pct: float = 5.0
    min_net_margin_pct: float = 10.0
    min_roas: float = 4.0
    pace_good_pct: float = 100.0
    pace_warn_pct: float = 90.0

    tiktok_source: str = "mock"  # mock | live | off
    shopee_source: str = "mock"
    lazada_source: str = "mock"

    tiktok_app_key: str = ""
    tiktok_app_secret: str = ""
    tiktok_access_token: str = ""
    tiktok_refresh_token: str = ""
    tiktok_shop_cipher: str = ""
    tiktok_base_url: str = "https://open-api.tiktokglobalshop.com"

    shopee_partner_id: int = 0
    shopee_partner_key: str = ""
    shopee_shop_id: int = 0
    shopee_access_token: str = ""
    shopee_refresh_token: str = ""
    shopee_base_url: str = "https://partner.shopeemobile.com"

    lazada_app_key: str = ""
    lazada_app_secret: str = ""
    lazada_access_token: str = ""
    lazada_refresh_token: str = ""
    lazada_base_url: str = "https://api.lazada.vn/rest"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


settings = Settings()
