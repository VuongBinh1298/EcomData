"""Theo dõi ads. Chạy sau mỗi lần sync (mỗi sync_interval_min): ghi cảnh báo giảm bất thường (tối đa 1 lần/24h cho mỗi luật)
và báo cáo so sánh tuần + target mỗi 2 ngày. Lỗi ở đây không được làm hỏng sync (xử lý ở sync.run_pipeline)."""
from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.analytics import core
from app.db import SessionLocal
from app.models import AdsEvent

REPORT_EVERY = timedelta(days=2)
ALERT_COOLDOWN = timedelta(hours=24)
VIEW_EVENT_DAYS = 14


def summarize(mon: dict) -> str:
    """Tóm tắt một dòng cho báo cáo 2 ngày: chi và ROAS (GMV Max) hoặc CTR (BASIC) của từng channel."""
    parts = []
    for c in mon["channels"]:
        cur = c["current"]
        metric = f"ROAS {cur['roas']:.2f}" if cur.get("roas") is not None else f"CTR {(cur['ctr'] or 0):.2%}"
        parts.append(f"{c['label']}: chi {(cur['spend'] or 0):,.0f}đ, {metric}")
    return "; ".join(parts)


async def run_checks() -> dict:
    from app.analytics import service

    f = await service.frames()
    mon = await asyncio.to_thread(core.ads_monitor, f["ads"], service.today(), float(service.thresholds()["min_roas"]))
    now = datetime.now(timezone.utc)
    created = {"report": 0, "alert": 0}
    async with SessionLocal() as s:
        last = await s.scalar(select(func.max(AdsEvent.created_at)).where(AdsEvent.kind == "report"))
        if last is None or now - last >= REPORT_EVERY:
            s.add(AdsEvent(created_at=now, kind="report", channel="all", key="report", level="info",
                           title=f"Báo cáo ads 7 ngày gần nhất ({mon['windows']['current'][0]:%d/%m}–{mon['windows']['current'][1]:%d/%m})",
                           detail=summarize(mon), payload=json.loads(json.dumps(mon, default=str))))
            created["report"] = 1
        for a in mon["alerts"]:
            k = f"{a['channel']}:{a['key']}"
            recent = await s.scalar(select(AdsEvent.id).where(AdsEvent.kind == "alert", AdsEvent.key == k,
                                                              AdsEvent.created_at >= now - ALERT_COOLDOWN).limit(1))
            if recent is None:
                s.add(AdsEvent(created_at=now, kind="alert", channel=a["channel"], key=k, level=a["level"], title=a["title"],
                               detail=f"{a['detail']} Đề xuất: {a['suggestion']}", payload={"suggestion": a["suggestion"]}))
                created["alert"] += 1
        await s.commit()
    return created


async def monitor_view(session) -> dict:
    from app.analytics import service

    mon = await service.get_ads_monitor()
    since = datetime.now(timezone.utc) - timedelta(days=VIEW_EVENT_DAYS)
    rows = (await session.scalars(select(AdsEvent).where(AdsEvent.created_at >= since)
                                  .order_by(AdsEvent.created_at.desc()).limit(100))).all()
    events = [{"id": r.id, "created_at": r.created_at, "kind": r.kind, "channel": r.channel, "level": r.level,
               "title": r.title, "detail": r.detail} for r in rows]
    last_report = next((e["created_at"] for e in events if e["kind"] == "report"), None)
    return {**mon, "events": events, "last_report_at": last_report, "checked_at": datetime.now(timezone.utc)}
