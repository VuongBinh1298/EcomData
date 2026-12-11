from datetime import datetime

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import settings
from app.sync import run_pipeline

scheduler = AsyncIOScheduler(timezone=settings.timezone)


def start() -> None:
    from app.connectors.tiktok_ads import run_gmvmax_daily

    # video GMV Max theo ngày: 07:00 mỗi ngày, khi số liệu hôm qua đã ổn định (chỉ chạy khi đã nhập token)
    scheduler.add_job(run_gmvmax_daily, "cron", hour=7, minute=0, id="gmvmax_daily", max_instances=1,
                      coalesce=True, misfire_grace_time=3600)
    scheduler.add_job(
        run_pipeline, "interval", minutes=settings.sync_interval_min, id="sync",
        next_run_time=datetime.now(settings.tz),  # run once at startup
        max_instances=1, coalesce=True, misfire_grace_time=120,
    )
    scheduler.start()


def reschedule() -> None:
    if scheduler.get_job("sync"):
        scheduler.reschedule_job("sync", trigger="interval", minutes=settings.sync_interval_min)
