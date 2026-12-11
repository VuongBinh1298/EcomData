import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import ORJSONResponse

from app import scheduler
from app.api.admin import router as admin_router
from app.api.auth import router as auth_router
from app.api.oauth import router as oauth_router
from app.api.lazada import public as lazada_public, router as lazada_router
from app.api.tiktok_ads_oauth import router as tiktok_ads_oauth_router
from app.api.shopee import public as shopee_public, router as shopee_router
from app.bootstrap import seed_market, seed_plans
from app.runtime_config import load_overrides
from app.api.routes import router
from app.config import settings
from app.db import init_db
from app.sandbox.tiktok import router as tiktok_sandbox

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await load_overrides()
    await seed_plans()
    await seed_market()
    scheduler.start()
    yield
    scheduler.scheduler.shutdown(wait=False)


app = FastAPI(title="Sales Analytics", lifespan=lifespan, default_response_class=ORJSONResponse)
app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://sale-analyze.local"], allow_methods=["*"], allow_headers=["*"])
app.include_router(auth_router)
app.include_router(router)
app.include_router(admin_router)
app.include_router(oauth_router)
app.include_router(shopee_public)
app.include_router(shopee_router)
app.include_router(lazada_public)
app.include_router(lazada_router)
app.include_router(tiktok_ads_oauth_router)
if "/sandbox/tiktok" in settings.tiktok_base_url:
    app.include_router(tiktok_sandbox)
