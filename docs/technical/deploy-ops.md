# Triển khai & vận hành (WSL2 Ubuntu 22.04)

- Domain: `sale-analyze.local` trong `/etc/hosts` (WSL) và `C:\Windows\System32\drivers\etc\hosts` (Windows) → 127.0.0.1.
- Docker Engine trong WSL (systemd bật trong `/etc/wsl.conf`). `docker compose`: `db` (postgres:16-alpine), `redis` (7-alpine), `web` (nginx:1.27-alpine :80, mount `frontend/dist` + `deploy/nginx.conf`).
- Backend: systemd `sales-analytics-api` (`deploy/sales-analytics-api.service`), user binh, `ExecStartPre` bật db+redis, `uv run --frozen uvicorn app.main:app :8000`, Restart=always.
- Cập nhật unit: `sudo cp deploy/sales-analytics-api.service /etc/systemd/system/ && sudo systemctl daemon-reload && sudo systemctl restart sales-analytics-api`.
- Frontend: build tĩnh `npx vite build` → nginx phục vụ ngay (không cần restart). Dev: `make frontend` (:5173, proxy /api).
- Log: `journalctl -u sales-analytics-api -f`; `docker compose logs web`.
- Xoá sạch DB: `make reset` (mất user, cấu hình, plan → phải tạo lại admin).
- Chuyển mock → live: xem `docs/skills/runbooks.md`.
