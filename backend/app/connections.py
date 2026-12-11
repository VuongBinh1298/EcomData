"""Trạng thái kết nối API từng sàn, hiển thị ở sidebar và banner cảnh báo.

Phân loại (chỉ dựa trên `{p}_SOURCE` và sync_logs của nguồn live, không gọi sàn):
- off        : nguồn off — chưa kết nối
- mock       : nguồn mock — dữ liệu giả, không tính KPI
- pending    : live, chưa có lần sync nào sau khi ủy quyền
- connected  : live, sync thành công gần đây
- failed     : live, chưa từng sync thành công (chưa ủy quyền hoặc lỗi ngay từ đầu)
- lost       : live, đã từng sync thành công nhưng lần gần nhất lỗi, hoặc quá lâu không sync được
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import settings
from app.connectors.registry import source_of
from app.db import SessionLocal
from app.models import Credential, SyncLog

PLATFORM_LABEL = {"tiktok": "TikTok Shop", "shopee": "Shopee", "lazada": "Lazada"}
MIN_STALE = timedelta(minutes=30)
STALE_FACTOR = 3  # quá 3 chu kỳ sync không có lần ok nào → mất kết nối


def _fmt(ts: datetime) -> str:
    return ts.astimezone(settings.tz).strftime("%d/%m %H:%M")


def _row(platform: str, source: str, state: str, message: str) -> dict:
    return {"platform": platform, "label": PLATFORM_LABEL[platform], "source": source, "state": state,
            "message": f"{PLATFORM_LABEL[platform]}: {message}"}


def evaluate(platform: str, source: str, has_token: bool, logs: list, now: datetime,
             interval_min: int, shop_name: str | None = None) -> dict:
    """`logs`: sync_logs của nguồn live sau khi ủy quyền, mới nhất trước."""
    if source == "off":
        return _row(platform, source, "off", "chưa kết nối (nguồn off)")
    if source == "mock":
        return _row(platform, source, "mock", "đang dùng dữ liệu mock, không tính vào số liệu")
    if source != "live":
        return _row(platform, source, "off", "chưa kết nối")
    if not has_token:
        return _row(platform, source, "failed", "kết nối không thành công — chưa có token, cần ủy quyền lại")
    if not logs:
        return _row(platform, source, "pending", "đã ủy quyền, đang chờ lần sync đầu tiên")

    last = logs[0]
    last_ok = next((x for x in logs if x.status == "ok"), None)
    if last.status == "error":
        if last_ok is None:
            return _row(platform, source, "failed", f"kết nối không thành công — {str(last.error or '')[:120]}")
        return _row(platform, source, "lost",
                    f"mất kết nối từ {_fmt(last.started_at)} — {str(last.error or '')[:120]}")
    if last_ok is None:
        return _row(platform, source, "pending", "đang chờ lần sync đầu tiên")
    ok_at = last_ok.finished_at or last_ok.started_at
    if now - ok_at > max(MIN_STALE, timedelta(minutes=interval_min * STALE_FACTOR)):
        return _row(platform, source, "lost", f"mất kết nối — không sync thành công từ {_fmt(ok_at)}")
    who = f" ({shop_name})" if shop_name else ""
    return _row(platform, source, "connected", f"đã kết nối{who} — sync lúc {_fmt(ok_at)}")


async def connection_states(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    out = []
    async with SessionLocal() as s:
        for p in PLATFORM_LABEL:
            source = source_of(p)
            cred = await s.get(Credential, p)
            extra = (cred.extra or {}) if cred else {}
            has_token = bool(cred and cred.access_token)
            authorized_at = extra.get("authorized_at")
            logs: list = []
            if source == "live":
                q = select(SyncLog).where(SyncLog.platform == p, SyncLog.source == "live")
                if authorized_at:
                    q = q.where(SyncLog.started_at >= datetime.fromisoformat(authorized_at))
                logs = list((await s.scalars(q.order_by(SyncLog.id.desc()).limit(20))).all())
            out.append(evaluate(p, source, has_token, logs, now, settings.sync_interval_min, extra.get("shop_name")))
    return out
