from app.config import settings
from app.connectors.base import Connector
from app.connectors.lazada import LazadaConnector
from app.connectors.mock import MockConnector
from app.connectors.shopee import ShopeeConnector
from app.connectors.tiktok import TikTokConnector

LIVE = {"tiktok": TikTokConnector, "shopee": ShopeeConnector, "lazada": LazadaConnector}
_mocks: dict[str, MockConnector] = {}


def source_of(platform: str) -> str:
    return getattr(settings, f"{platform}_source", "off")


def build_connector(platform: str, access_token: str | None = None) -> Connector | None:
    src = source_of(platform)
    if src == "mock":
        return _mocks.setdefault(platform, MockConnector(platform))
    if src == "live":
        return LIVE[platform](access_token)
    return None


def reset() -> None:
    _mocks.clear()
