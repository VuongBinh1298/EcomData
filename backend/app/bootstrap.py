"""Startup seeding + one-off admin bootstrap CLI.

    uv run python -m app.bootstrap create-admin <username>   # only works while NO admin exists
"""
import asyncio
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select

from app.db import SessionLocal, init_db
from app.models import AdSpend, MarketSignal, TargetPlan, User
from app.security import hash_password

DATA = Path(__file__).resolve().parents[2] / "data"


async def seed_plans() -> None:
    """Load data/plan_YYYY-MM.json files that are not in the DB yet."""
    async with SessionLocal() as s:
        for f in sorted(DATA.glob("plan_*.json")):
            plan = json.loads(f.read_text(encoding="utf-8"))
            if not await s.get(TargetPlan, plan["month"]):
                s.add(TargetPlan(month=plan["month"], data=plan, updated_at=datetime.now(timezone.utc)))
        await s.commit()


async def seed_market() -> None:
    """Market signals snapshot + attribution for imported TikTok ad spend (data/*.json)."""
    f = DATA / "market_signals.json"
    async with SessionLocal() as s:
        if f.exists():
            for key, v in json.loads(f.read_text(encoding="utf-8")).items():
                if not await s.get(MarketSignal, key):
                    s.add(MarketSignal(key=key, data=v["data"], source=v["source"], fetched_at=datetime.now(timezone.utc)))
        for g in DATA.glob("tiktok_ads_*.json"):
            raw = json.loads(g.read_text(encoding="utf-8"))
            for day, (cost, revenue, _orders) in raw.get("gmvmax_daily", {}).items():
                row = await s.scalar(select(AdSpend).where(AdSpend.platform == "tiktok",
                                                           AdSpend.day == datetime.fromisoformat(day).date()))
                if row and row.attributed_gmv is None and row.source == "manual":
                    row.attributed_gmv, row.source = float(revenue), "import"
                    row.impressions = raw.get("basic_impressions_daily", {}).get(day)
        await s.commit()


async def create_admin(username: str) -> None:
    await init_db()
    async with SessionLocal() as s:
        if await s.scalar(select(func.count()).select_from(User).where(User.role == "admin")):
            sys.exit("Đã có tài khoản admin — không tạo thêm.")
        pw = secrets.token_urlsafe(12)
        s.add(User(username=username.lower(), full_name="Administrator", password_hash=hash_password(pw),
                   role="admin", active=True, created_at=datetime.now(timezone.utc)))
        await s.commit()
    print(f"admin={username.lower()}\npassword={pw}\n(Đổi mật khẩu ngay sau khi đăng nhập)")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "create-admin":
        asyncio.run(create_admin(sys.argv[2]))
    else:
        sys.exit(__doc__)
