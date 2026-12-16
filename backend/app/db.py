from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

engine = create_async_engine(settings.database_url, pool_size=10, max_overflow=5, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    from app import models  # noqa: F401  (register tables)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # lightweight additive migrations for tables created by earlier versions
        from sqlalchemy import text

        for ddl in (
            "ALTER TABLE ad_spend ADD COLUMN IF NOT EXISTS attributed_gmv double precision",
            "ALTER TABLE ad_spend ADD COLUMN IF NOT EXISTS impressions double precision",
            "ALTER TABLE ad_spend ADD COLUMN IF NOT EXISTS clicks double precision",
            "ALTER TABLE ad_spend ADD COLUMN IF NOT EXISTS source varchar(16) NOT NULL DEFAULT 'manual'",
            "ALTER TABLE ad_spend ADD COLUMN IF NOT EXISTS gmvmax_cost double precision",
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS buyer_shipping_fee double precision NOT NULL DEFAULT 0",
            # sửa dữ liệu (idempotent): Lazada shipped_back_* từng bị chuẩn hoá nhầm thành TO_SHIP
            "UPDATE orders SET status = 'RETURNED' WHERE platform = 'lazada' AND raw_status LIKE 'shipped\\_back%' "
            "AND status <> 'RETURNED'",
        ):
            await conn.execute(text(ddl))


async def get_session():
    async with SessionLocal() as session:
        yield session
