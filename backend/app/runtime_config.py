"""Admin-editable settings stored in DB and overlaid on top of .env values at runtime."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import AppSetting
from app.security import decrypt, encrypt


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    group: str
    type: str = "str"  # str | int | float | secret | choice
    choices: tuple[str, ...] = ()
    help: str = ""


SRC = ("mock", "live", "off")
FIELDS: list[Field] = [
    # ---- TikTok Shop
    Field("tiktok_source", "Nguồn dữ liệu", "TikTok Shop", "choice", SRC),
    Field("tiktok_app_key", "App Key", "TikTok Shop"),
    Field("tiktok_app_secret", "App Secret", "TikTok Shop", "secret"),
    Field("tiktok_base_url", "API base URL", "TikTok Shop", help="Mặc định https://open-api.tiktokglobalshop.com"),
    Field("tiktok_shop_cipher", "Shop cipher", "TikTok Shop", help="Tự điền khi kết nối OAuth; chỉ sửa khi cần"),
    # ---- TikTok Ads (Marketing API, for ad spend / GMV Max / market signals)
    Field("tiktok_ads_app_id", "Marketing API App ID", "TikTok Ads",
          help="App tại business-api.tiktok.com; dùng để kết nối OAuth tại /oauth/tiktok-ads/start"),
    Field("tiktok_ads_app_secret", "Marketing API App Secret", "TikTok Ads", "secret"),
    Field("tiktok_ads_access_token", "Marketing API access token", "TikTok Ads", "secret",
          help="Tự điền khi kết nối OAuth; hoặc dán token tạo thủ công"),
    Field("tiktok_ads_advertiser_id", "Advertiser ID", "TikTok Ads", help="vd 7426297351121420289"),
    Field("tiktok_ads_store_id", "Store ID (GMV Max)", "TikTok Ads", help="vd 7495962403621538518"),
    # ---- Shopee
    Field("shopee_source", "Nguồn dữ liệu", "Shopee", "choice", SRC),
    Field("shopee_partner_id", "Partner ID", "Shopee", "int"),
    Field("shopee_partner_key", "Partner Key", "Shopee", "secret"),
    Field("shopee_shop_id", "Shop ID", "Shopee", "int"),
    Field("shopee_access_token", "Access token", "Shopee", "secret"),
    Field("shopee_refresh_token", "Refresh token", "Shopee", "secret"),
    # ---- Lazada
    Field("lazada_source", "Nguồn dữ liệu", "Lazada", "choice", SRC),
    Field("lazada_app_key", "App Key", "Lazada"),
    Field("lazada_app_secret", "App Secret", "Lazada", "secret"),
    Field("lazada_access_token", "Access token", "Lazada", "secret"),
    Field("lazada_refresh_token", "Refresh token", "Lazada", "secret"),
    # ---- Sync
    Field("sync_interval_min", "Chu kỳ đồng bộ (phút)", "Đồng bộ", "int", help="5–60"),
    Field("history_days", "Số ngày lịch sử khi sync lần đầu", "Đồng bộ", "int"),
    # ---- Thresholds
    Field("overdue_grace_days", "Số ngày trễ cho phép trước khi báo 'quá hạn về ví'", "Ngưỡng phân tích", "int"),
    Field("mismatch_tolerance_pct", "Sai lệch đối soát cho phép (%)", "Ngưỡng phân tích", "float"),
    Field("low_margin_pct", "Cảnh báo biên mỏng dưới (%) — SKU nhóm A", "Ngưỡng phân tích", "float"),
    Field("high_return_pct", "Cảnh báo tỷ lệ hoàn SKU trên (%)", "Ngưỡng phân tích", "float"),
    Field("max_cancel_pct", "Health: tỷ lệ huỷ tối đa (%)", "Ngưỡng health", "float"),
    Field("min_net_margin_pct", "Health: biên lợi nhuận ròng tối thiểu (%)", "Ngưỡng health", "float"),
    Field("min_roas", "Health: ROAS tối thiểu (GMV / chi phí ads)", "Ngưỡng health", "float"),
    Field("target_net_margin_pct", "Đề xuất: biên lợi nhuận ròng mong muốn sau ads (%)", "Ngưỡng health", "float"),
    Field("pace_good_pct", "Health: % đạt luỹ kế được coi là TỐT từ", "Ngưỡng health", "float"),
    Field("pace_warn_pct", "Health: % đạt luỹ kế CẢNH BÁO từ (dưới mức này là XẤU)", "Ngưỡng health", "float"),
]
BY_KEY = {f.key: f for f in FIELDS}
_ENV_DEFAULTS = {f.key: getattr(settings, f.key, "") for f in FIELDS}  # captured before DB overrides


def _cast(f: Field, raw: str):
    if f.type == "int":
        return int(float(raw))
    if f.type == "float":
        return float(raw)
    if f.type == "choice" and raw not in f.choices:
        raise ValueError(f"{f.label}: giá trị phải là {', '.join(f.choices)}")
    return raw


def mask(v: str) -> str:
    return "" if not v else ("•" * 8 + v[-4:] if len(v) > 8 else "•" * 8)


def public_view() -> list[dict]:
    out = []
    for f in FIELDS:
        v = getattr(settings, f.key, "")
        out.append({"key": f.key, "label": f.label, "group": f.group, "type": f.type, "choices": list(f.choices),
                    "help": f.help, "has_value": v not in ("", 0, None),
                    "value": mask(str(v)) if f.type == "secret" else v})
    return out


async def load_overrides() -> None:
    async with SessionLocal() as s:
        rows = (await s.scalars(select(AppSetting))).all()
    for r in rows:
        f = BY_KEY.get(r.key)
        if not f:
            continue
        raw = decrypt(r.value) if f.type == "secret" else r.value
        if raw != "":
            setattr(settings, f.key, _cast(f, raw))


async def save(values: dict, username: str) -> list[str]:
    changed = []
    async with SessionLocal() as s:
        for key, raw in values.items():
            f = BY_KEY.get(key)
            if f is None:
                raise ValueError(f"Không có cấu hình '{key}'")
            raw = "" if raw is None else str(raw).strip()
            if f.type == "secret" and (raw == "" or raw.startswith("•")):
                continue  # empty/masked = keep existing secret
            value = _cast(f, raw) if raw != "" else None
            if key == "sync_interval_min" and value is not None and not 5 <= value <= 60:
                raise ValueError("Chu kỳ đồng bộ phải trong khoảng 5–60 phút")
            row = await s.get(AppSetting, key) or AppSetting(key=key)
            row.value = encrypt(raw) if f.type == "secret" else raw
            row.updated_at, row.updated_by = datetime.now(timezone.utc), username
            s.add(row)
            setattr(settings, key, value if value is not None else _ENV_DEFAULTS[key])
            changed.append(key)
        await s.commit()
    return changed
