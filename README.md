# Sales Analytics (TikTok Shop · Shopee · Lazada)

App chạy local: gom đơn từ 3 sàn **mỗi 10 phút**, phân tích hiệu suất sản phẩm, dự báo, dòng tiền & lời/lỗ.

## Chạy
App đã cài sẵn và tự chạy khi WSL khởi động: **http://sale-analyze.local** (API docs: http://sale-analyze.local/docs)
- Backend + lịch sync: systemd service `sales-analytics-api` (`sudo systemctl status|restart sales-analytics-api`, log: `journalctl -u sales-analytics-api -f`)
- Postgres, Redis, nginx (cổng 80): `docker compose ps`
- Sửa frontend xong: `cd frontend && npx vite build` (nginx phục vụ `frontend/dist`). Dev có hot reload: `make frontend` → http://localhost:5173

## TikTok Shop demo (sandbox giả lập)
TikTok Shop không có API sample công khai (sandbox thật cần tài khoản Partner Center + app_key).
`backend/app/sandbox/tiktok.py` giả lập API 202309 (orders/search, statements, statement_transactions), kiểm tra chữ ký HMAC
và access token. App gọi nó qua **connector thật** (`TIKTOK_SOURCE=live`, `TIKTOK_BASE_URL=http://127.0.0.1:8000/sandbox/tiktok`).
Khi có key thật: xoá `TIKTOK_BASE_URL` khỏi `.env`, điền key/token, xoá dữ liệu tiktok cũ, restart service.

## Kiến trúc
- **FastAPI** (async) + **APScheduler** (job sync mỗi `SYNC_INTERVAL_MIN`, không chạy chồng)
- **PostgreSQL 16** (upsert theo `platform+order_id`, sync tăng dần theo `update_time`, overlap 5 phút)
- **Redis**: cache kết quả phân tích, khoá theo "data version" tăng sau mỗi lần sync → dashboard luôn đọc từ cache
- **Polars** cho tổng hợp, **statsforecast** (AutoETS mùa vụ tuần, Croston cho SKU bán thưa) cho dự báo
- **React + Vite + TanStack Query + Recharts** (tự refetch mỗi 60s)

## Phân tích có sẵn
| Trang | Kỹ thuật |
|---|---|
| Tổng quan | KPI so kỳ trước (GMV, DT thuần, LN, AOV, huỷ/hoàn), GMV theo sàn, gợi ý tự động |
| Sản phẩm | Phân bổ phí sàn về từng dòng hàng → LN/biên theo SKU, **ABC/Pareto**, **ma trận BCG**, tăng trưởng, tỷ lệ huỷ/hoàn, GMV theo sàn |
| Dự báo | AutoETS + khoảng tin cậy 80%, nhu cầu SKU 7/30 ngày, phát hiện bất thường (z-score 28 ngày) |
| Dòng tiền | Phân loại tiền: đã về ví / chờ đối soát / đang giao / phí hoàn / huỷ; dự kiến tiền về theo ngày (độ trễ đối soát từng sàn); **đơn quá hạn chưa về**; **đối soát lệch tiền** |
| Lời / Lỗ | P&L theo ngày/tuần/tháng & theo sàn: GMV → voucher → DT thuần → giá vốn → phí sàn → ship → hoàn → ads → LN ròng |
| Khách hàng | RFM → phân khúc + hành động gợi ý |

## Chuyển từ mock sang API thật
Trong `.env`: đặt `SHOPEE_SOURCE=live` + điền key/token, restart backend. Token được tự refresh & lưu trong bảng `credentials`.
Connector thật nằm ở `backend/app/connectors/{tiktok,shopee,lazada}.py` — **cần kiểm tra lại với tài liệu từng sàn khi có key**
(tên trường phí trong response, endpoint finance). Lần đầu sync live sẽ kéo `HISTORY_DAYS` ngày lịch sử.
Khi đổi nguồn mock → live nên `make reset` để xoá dữ liệu giả.

## Giới hạn hiện tại
- Lazada: phí sàn chưa tách từ finance transactions (đang ước tính escrow = GMV − voucher shop).
- Chưa có dữ liệu tồn kho → bảng dự báo SKU đưa ra nhu cầu/ngày, chưa tính điểm đặt hàng.
- Schema tạo bằng `create_all` (chưa dùng Alembic migrations).

## Đăng nhập & phân quyền
- 2 role: **admin** (toàn quyền: Cấu hình & API key, Quản lý user, Sync, kế hoạch mục tiêu) và **seller** (xem mọi báo cáo, nhập giá vốn & chi phí ads, đổi mật khẩu của mình).
- Chỉ có **1 admin**, tạo 1 lần bằng CLI (bị từ chối nếu đã có admin):
  `cd backend && uv run python -m app.bootstrap create-admin admin`
- Giao diện/API chỉ tạo được seller; không sửa/xoá được admin.
- Session cookie httpOnly 7 ngày; khoá đăng nhập 5 phút sau 5 lần sai.
- API key nhập ở *Cấu hình & API key* được mã hoá (Fernet, khoá `APP_SECRET_KEY` trong `.env`) và ghi đè giá trị `.env` khi chạy. Mất `APP_SECRET_KEY` = phải nhập lại key.

## Health vs kế hoạch
- Base lấy từ `data/plan_YYYY-MM.json` (tự nạp khi khởi động nếu tháng đó chưa có trong DB); admin tải xuống/upload ở trang Cấu hình.
- Tính trên ngày đã trọn: % đạt luỹ kế, còn phải bán, cần bán/ngày, run-rate, theo kênh/tuần/SKU + các chỉ số AOV, đơn, huỷ, hoàn, biên ròng, ROAS so với ngưỡng (admin chỉnh).
- SKU kế hoạch khớp với đơn theo trường `sku` (nếu điền) hoặc tên sản phẩm.

## Đề xuất chiến lược (`/strategy`)
Phương pháp: unit economics (ROAS hoà vốn/mục tiêu), phân bổ ngân sách theo ROAS biên (đường cong log, chặn ≤ ROAS TB),
ABC × BCG × biên × tồn kho + ICE, ma trận GE-McKinsey rút gọn cho kênh, phễu theo nguồn traffic, CLV/CAC (3:1), RFM,
chỉ số mùa vụ, khoảng cách kế hoạch, hashtag xu hướng.
Nguồn thêm: TikTok Shop Analytics API (`/analytics/202405/shop/performance` — GMV/traffic theo LIVE/Video/Thẻ), product search
(giá/tồn kho), Shopee Ads `get_all_cpc_ads_daily_performance` + item base/extra info (chưa kiểm chứng với production),
TikTok Marketing API (chi phí BASIC + GMV Max, trending hashtag, gợi ý GMV Max) — nhập token ở Cấu hình → TikTok Ads.
Dữ liệu thị trường ngành: không sàn nào có API; `data/market_signals.json` chứa số công khai (Metric) + snapshot TikTok trends,
admin sửa qua `PUT /api/admin/market-signals/{key}`.
