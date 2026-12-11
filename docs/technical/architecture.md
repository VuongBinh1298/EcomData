# Kiến trúc

```
Windows/WSL hosts: sale-analyze.local → 127.0.0.1
nginx (docker, :80) ── /            → frontend/dist (React build)
                    ├─ /api, /docs, /openapi.json, /oauth/ → host.docker.internal:8000
FastAPI (systemd sales-analytics-api, uv, :8000)
  ├─ APScheduler: run_pipeline mỗi sync_interval_min (max_instances=1, coalesce)
  │    sync_platform(tiktok|shopee|lazada) → upsert orders/items/settlements → _sync_extras (traffic, product, ads)
  │    → tiktok_ads.sync() (6h/lần) → bump data version → warm_cache → ads_watch.run_checks (cảnh báo + báo cáo 2 ngày)
  ├─ analytics/service.py: load frames (Polars) → core/forecast/health/strategy → cache Redis theo data version
  └─ sandbox/tiktok.py: giả lập TikTok Shop API (ký HMAC, token) cho demo
Postgres 16 (docker, :5432, volume pgdata) · Redis 7 (docker, :6379)
```

## Stack
Backend: Python 3.12, FastAPI async, SQLAlchemy 2 async + asyncpg, APScheduler, httpx + tenacity, Polars, statsforecast, orjson, cryptography. Quản lý bằng **uv** (`backend/pyproject.toml`, `uv.lock`).
Frontend: React 19, Vite 8, TypeScript, TanStack Query, Recharts 3, react-router 7. Node qua **nvm**.

## Bố cục thư mục
```
backend/app/
  main.py            lifespan: init_db → load_overrides → seed_plans → seed_market → scheduler
  config.py          Settings (pydantic-settings, .env)
  runtime_config.py  FIELDS cấu hình admin chỉnh, ghi đè settings
  security.py        mật khẩu, session, throttle, Fernet
  bootstrap.py       seed plan/market, CLI create-admin
  db.py models.py cache.py scheduler.py sync.py
  connectors/        base, http (ký request), mock, tiktok, shopee, lazada, tiktok_ads, registry
  analytics/         core, forecast, health, strategy, service (cache + orchestration)
  api/               routes (user), admin, auth, oauth
  sandbox/tiktok.py
backend/tests/       pytest
frontend/src/        api.ts auth.tsx rangeQuery.ts format.ts App.tsx pages/ components/ styles.css
data/                plan_*.json, market_signals.json, tiktok_ads_*.json (seed)
deploy/              nginx.conf, sales-analytics-api.service
```

## Luồng cache
`service._k(name, params…, data_version)` → Redis. Sync xong tăng `data_version` → mọi key cũ tự hết hiệu lực; `warm_cache` tính trước các view mặc định.
Lưu dữ liệu nhập tay (costs/ads/plan/settings) cũng phải bump version.
