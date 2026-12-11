# Triển khai & vận hành (WSL2 Ubuntu 22.04)

- Domain: `sale-analyze.local` trong `/etc/hosts` (WSL) và `C:\Windows\System32\drivers\etc\hosts` (Windows) → 127.0.0.1.
- Docker Engine trong WSL (systemd bật trong `/etc/wsl.conf`). `docker compose`: `db` (postgres:16-alpine), `redis` (7-alpine), `web` (nginx:1.27-alpine :80, mount `frontend/dist` + `deploy/nginx.conf`).
- Backend: systemd `sales-analytics-api` (`deploy/sales-analytics-api.service`), user binh, `ExecStartPre` bật db+redis, `uv run --frozen uvicorn app.main:app :8000`, Restart=always.
- Cập nhật unit: `sudo cp deploy/sales-analytics-api.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl restart sales-analytics-api`.
- Frontend: build tĩnh `npx vite build` → nginx phục vụ ngay (không cần restart). Dev: `make frontend` (:5173, proxy /api).
- Log: `journalctl -u sales-analytics-api -f`; `docker compose logs web`.
- Xoá sạch DB: `make reset` (mất user, cấu hình, plan → phải tạo lại admin).
- Chuyển mock → live: xem `docs/skills/runbooks.md`.

## Server production (smilenutsdata.com, Ubuntu 26.04, không Docker) — 2026-12-11
- Code: `/var/www/EcomData`, user hệ thống `ecomdata`. PostgreSQL + Redis cài bằng apt (Redis dùng db 5). Python 3.12 do uv quản lý tại `/opt/uv-python` (`backend/.python-version`).
- Backend: `deploy/ecomdata-api.service` → `/etc/systemd/system/` (uvicorn 127.0.0.1:8000, `--proxy-headers`). Log: `journalctl -u ecomdata-api -f`.
- Nginx: `deploy/smilenutsdata.nginx.conf` → `/etc/nginx/conf.d/` (SSL Let's Encrypt do certbot quản lý; `/docs`, `/redoc`, `/openapi.json` trả 404).
- Cập nhật: `git pull` → `cd backend && UV_PYTHON_INSTALL_DIR=/opt/uv-python uv sync --frozen` → `cd frontend && npm ci && npm run build` → `chown -R ecomdata:ecomdata /var/www/EcomData` → `systemctl restart ecomdata-api`.
- **Tự động deploy**: `ecomdata-deploy.timer` (mỗi 60 giây) chạy `/usr/local/sbin/ecomdata-auto-deploy` (bản cài của `deploy/auto-deploy.sh`, root; sửa script thì `install -m 755 deploy/auto-deploy.sh /usr/local/sbin/ecomdata-auto-deploy`): có commit mới trên `origin/main` → fast-forward → `uv sync` → pytest → build frontend vào thư mục tạm rồi đổi chỗ (nếu `frontend/` đổi) → restart API → kiểm tra health; lỗi bất kỳ bước nào thì quay về commit cũ. Không deploy nếu server có file sửa tay chưa commit. Log: `journalctl -u ecomdata-deploy -f`. Tạm dừng: `systemctl stop ecomdata-deploy.timer`.
