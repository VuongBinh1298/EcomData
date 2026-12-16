"""Analytics + data-entry API (any logged-in user)."""
import csv
import io
from datetime import date, timedelta
from typing import Literal

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics import service
from app.cache import bump_version
from app.config import settings
from app.connections import connection_states
from app.connectors.registry import source_of
from app.db import get_session
from app.models import AdSpend, ProductCost, TargetPlan
from app.scheduler import scheduler
from app.security import current_user
from app.sync import PLATFORMS

router = APIRouter(prefix="/api", dependencies=[Depends(current_user)])
MAX_SPAN = 400


class Range:
    def __init__(self, default: int):
        self.default = default

    def __call__(self, start: date | None = Query(None), end: date | None = Query(None)) -> tuple[date, date]:
        if start is None or end is None:
            return service.default_range(self.default)
        if start > end:
            raise HTTPException(400, "Ngày bắt đầu phải trước ngày kết thúc")
        if (end - start).days + 1 > MAX_SPAN:
            raise HTTPException(400, f"Khoảng thời gian tối đa {MAX_SPAN} ngày")
        return start, end


R30, R90, R365 = Range(30), Range(90), Range(365)


@router.get("/status")
async def status():
    job = scheduler.get_job("sync")
    return {"next_sync": job.next_run_time if job else None, "interval_min": settings.sync_interval_min,
            "sources": {p: source_of(p) for p in PLATFORMS}, "connections": await connection_states(),
            "today": service.today(),
            "thresholds": service.thresholds()}


@router.get("/overview")
async def overview(r=Depends(R30)):
    return await service.get_overview(*r)


@router.get("/ads/channels")
async def ads_channels(r=Depends(R30)):
    return await service.get_ads_channels(*r)


@router.get("/ads/breakdown")
async def ads_breakdown(r=Depends(R30)):
    return await service.get_ad_breakdown(*r)


class ChangeIn(BaseModel):
    day: date
    note: str = Field(min_length=1, max_length=255)


@router.get("/ads/changes")
async def list_changes(session: AsyncSession = Depends(get_session)):
    from app.models import AdChangeEvent

    rows = (await session.scalars(select(AdChangeEvent).order_by(AdChangeEvent.day.desc()).limit(200))).all()
    return [{"id": r.id, "day": r.day, "note": r.note, "created_by": r.created_by} for r in rows]


@router.post("/ads/changes")
async def add_change(body: ChangeIn, user=Depends(current_user), session: AsyncSession = Depends(get_session)):
    from datetime import datetime, timezone

    from app.models import AdChangeEvent

    ev = AdChangeEvent(day=body.day, note=body.note.strip(), created_by=user.username, created_at=datetime.now(timezone.utc))
    session.add(ev)
    await session.commit()
    return {"id": ev.id, "day": ev.day, "note": ev.note}


@router.delete("/ads/changes/{change_id}")
async def delete_change(change_id: int, session: AsyncSession = Depends(get_session)):
    from app.models import AdChangeEvent

    await session.execute(delete(AdChangeEvent).where(AdChangeEvent.id == change_id))
    await session.commit()
    return {"ok": True}


@router.get("/ads/changes/{change_id}/compare")
async def change_compare(change_id: int):
    res = await service.get_gmvmax_change_compare(change_id)
    if res is None:
        raise HTTPException(404, "Không tìm thấy mốc điều chỉnh")
    return res


@router.get("/ads/monitor")
async def ads_monitor(session: AsyncSession = Depends(get_session)):
    from app.analytics import ads_watch

    return await ads_watch.monitor_view(session)


@router.get("/products")
async def products(r=Depends(R30)):
    return await service.get_products(*r)


@router.get("/forecast")
async def forecast(horizon: int = Query(30, ge=7, le=90), start: date | None = None):
    return await service.get_forecast(horizon, start)


@router.get("/cashflow")
async def cashflow(r=Depends(R90), platform: Literal["all", "tiktok", "shopee", "lazada"] = "all"):
    return await service.get_cashflow(*r, platform)


@router.get("/wallet")
async def wallet(r=Depends(R30), platform: Literal["all", "tiktok", "shopee", "lazada"] = "all"):
    return await service.get_wallet(platform, *r)


@router.get("/money")
async def money(r=Depends(R90), platform: Literal["all", "tiktok", "shopee", "lazada"] = "all"):
    """Ảnh chụp tiền hiện tại (ví + luồng đơn); start/end chỉ áp cho lịch sử chốt theo ngày."""
    return await service.get_money(*r, platform)


@router.get("/pnl")
async def pnl(r=Depends(R90), period: Literal["day", "week", "month"] = "week"):
    return await service.get_pnl(*r, period)


@router.get("/customers/rfm")
async def rfm(r=Depends(R365)):
    return await service.get_rfm(*r)


@router.get("/insights")
async def insights(r=Depends(R30)):
    return await service.get_insights(*r)


# ---- strategy recommendations ----
@router.get("/strategy")
async def strategy(r=Depends(R90)):
    return await service.get_strategy(*r)


@router.get("/strategy/sources")
async def strategy_sources():
    return await service.get_sources()


# ---- health vs monthly plan ----
@router.get("/health-check/months")
async def plan_months(session: AsyncSession = Depends(get_session)):
    return [r.month for r in (await session.scalars(select(TargetPlan).order_by(TargetPlan.month.desc()))).all()]


@router.get("/health-check")
async def health_check(month: str | None = None, session: AsyncSession = Depends(get_session)):
    month = month or service.today().strftime("%Y-%m")
    plan = await session.get(TargetPlan, month)
    if not plan:
        raise HTTPException(404, f"Chưa có kế hoạch mục tiêu cho tháng {month}")
    return await service.get_health(plan.data)


# ---- cost of goods & ad spend (inputs for P&L) ----
class CostIn(BaseModel):
    sku: str
    name: str = ""
    cost_price: float


@router.get("/costs")
async def list_costs(session: AsyncSession = Depends(get_session)):
    known = {c.sku: c for c in (await session.scalars(select(ProductCost))).all()}
    f = await service.frames()
    skus = f["items"].group_by("sku").agg(pl.col("product_name").first()).to_dicts()
    seen = {r["sku"] for r in skus}
    out = [{"sku": r["sku"], "name": r["product_name"],
            "cost_price": known[r["sku"]].cost_price if r["sku"] in known else None} for r in skus]
    out += [{"sku": k, "name": v.name, "cost_price": v.cost_price} for k, v in known.items() if k not in seen]
    return sorted(out, key=lambda r: r["sku"])


async def _save_costs(session, rows: list[CostIn]):
    if not rows:
        return
    if any(r.cost_price < 0 for r in rows):
        raise HTTPException(400, "Giá vốn không được âm")
    stmt = insert(ProductCost).values([r.model_dump() for r in rows])
    stmt = stmt.on_conflict_do_update(index_elements=["sku"],
                                      set_={"cost_price": stmt.excluded.cost_price, "name": stmt.excluded.name})
    await session.execute(stmt)
    await session.commit()
    await bump_version()


@router.put("/costs")
async def put_costs(rows: list[CostIn], session: AsyncSession = Depends(get_session)):
    await _save_costs(session, rows)
    return {"saved": len(rows)}


def parse_cost_csv(text: str) -> list[CostIn]:
    """CSV header: barcode,cost_price[,name]. Barcode là khoá duy nhất (SKU thống nhất 3 sàn); 'sku' vẫn được chấp nhận làm tên cột."""
    try:
        rows = []
        for r in csv.DictReader(io.StringIO(text)):
            code = (r.get("barcode") or r.get("sku") or "").strip()
            if code:
                rows.append(CostIn(sku=code, name=(r.get("name") or "").strip(), cost_price=float(r["cost_price"])))
    except (KeyError, ValueError, TypeError) as e:
        raise HTTPException(400, f"CSV cần cột barcode,cost_price: {e}")
    return rows


@router.post("/costs/upload")
async def upload_costs(file: UploadFile, session: AsyncSession = Depends(get_session)):
    """CSV with header: barcode,cost_price[,name]"""
    rows = parse_cost_csv((await file.read()).decode("utf-8-sig"))
    await _save_costs(session, rows)
    return {"saved": len(rows)}


class AdIn(BaseModel):
    day: date
    platform: Literal["tiktok", "shopee", "lazada"]
    amount: float


@router.get("/ads")
async def list_ads(session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(select(AdSpend).order_by(AdSpend.day.desc()).limit(200))).all()
    return [{"day": r.day, "platform": r.platform, "amount": r.amount} for r in rows]


@router.put("/ads")
async def put_ads(rows: list[AdIn], session: AsyncSession = Depends(get_session)):
    if any(r.amount < 0 for r in rows):
        raise HTTPException(400, "Chi phí không được âm")
    stmt = insert(AdSpend).values([r.model_dump() for r in rows])
    stmt = stmt.on_conflict_do_update(index_elements=["day", "platform"], set_={"amount": stmt.excluded.amount})
    await session.execute(stmt)
    await session.commit()
    await bump_version()
    return {"saved": len(rows)}


@router.delete("/ads/{day}/{platform}")
async def delete_ad(day: date, platform: str, session: AsyncSession = Depends(get_session)):
    await session.execute(delete(AdSpend).where(AdSpend.day == day, AdSpend.platform == platform))
    await session.commit()
    await bump_version()
    return {"ok": True}
