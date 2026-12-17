# API (prefix `/api`; OpenAPI tại `/docs`)

Mọi route cần đăng nhập (`current_user`), trừ `/api/auth/login` và callback OAuth. Tham số khoảng ngày: `start`, `end` (YYYY-MM-DD; mặc định 30 ngày; tối đa 400 ngày).

## Auth — `api/auth.py`
`POST /auth/login` · `POST /auth/logout` · `GET /auth/me` · `POST /auth/change-password`

## User — `api/routes.py`
| Method | Path | Ghi chú |
|---|---|---|
| GET | /status | next_sync, interval, sources, connections (trạng thái kết nối từng sàn: connected/pending/failed/lost/off/mock), today, thresholds |
| GET | /overview (kèm customers, customer_types, funnel, traffic_sources, ads_channels, ads_daily, cac, acos; khoá cũ giữ nguyên), /insights (chỉ cảnh báo đơn/tiền về) | start,end,platform=all\|tiktok\|shopee\|lazada (mặc định all) |
| GET | /cashflow, /customers/rfm | start,end (cashflow thêm platform) |
| GET | /pnl | start,end,period=day|week|month |
| GET | /money | start,end (chỉ cho `history`), platform=all|tiktok|shopee|lazada (mặc định all) → summary (total, wallet, in_flow, by_platform), matrix (giai đoạn × sàn, estimated, methods), items (đơn chưa về ví), history, fetched_at |
| GET | /cashflow | start,end,platform=all|tiktok|shopee|lazada (mặc định all) |
| GET | /wallet | start,end,platform=all|tiktok|shopee|lazada (mặc định all; all = không số dư, thêm by_platform, daily in_<sàn>/out_<sàn>) → summary (vào/ra/rút, số dư đầu/cuối), daily, by_type, transactions, coverage |
| GET | /forecast | horizon, start (display) |
| GET | /health-check/months, /health-check?month=YYYY-MM | |
| GET/PUT | /costs ; POST /costs/upload | CSV sku,cost_price |
| GET/PUT | /ads ; DELETE /ads/{day}/{platform} | nhập tay = manual |
| GET | /ads/breakdown | start, end → campaign theo channel (GMV Max, BASIC); mỗi campaign có `videos` (ad/video) và trạng thái; `video_window` = cửa sổ số liệu video GMV Max |
| GET / POST / DELETE | /ads/changes, /ads/changes/{id} | mốc điều chỉnh ads (ngày + ghi chú) |
| GET | /ads/changes/{id}/compare | ROI từng video GMV Max: 7 ngày trước mốc vs mốc + 6 ngày sau; `ready` = đủ ≥ 5 ngày sau |
| POST | /admin/gmvmax/sync | kéo video GMV Max theo ngày ngay (cùng logic job 07:00) |
| GET | /ads/monitor | So sánh 7 ngày/target theo channel, cảnh báo hiện tại, lịch sử cảnh báo & báo cáo 14 ngày (`events`), `checked_at` |

## Admin — `api/admin.py` (`require_admin`)
`GET/PUT /admin/settings` · `GET/POST /admin/users`, `PATCH/DELETE /admin/users/{id}` (chỉ seller) · `GET /admin/targets/{month}`, `PUT /admin/targets`, `POST /admin/targets/upload` · `GET/PUT /admin/market-signals/{key}` · `POST /admin/tiktok-ads/sync` · `POST /admin/sync/run` · `GET /admin/sync/logs`

## OAuth — `api/oauth.py`
`POST /api/admin/oauth/tiktok/exchange` · `GET /api/admin/oauth/tiktok/status` · `GET /oauth/tiktok/callback` (redirect URL đăng ký với TikTok). Lỗi TikTok khi lấy danh sách shop (ví dụ 105005 thiếu scope) trả 400 với thông báo tiếng Việt, không trả 500.

## Sandbox — `sandbox/tiktok.py` (`/sandbox/tiktok/...`)
Giả lập API 202309 orders/search, finance statements, statement_transactions, 202405 analytics shop/performance, 202502 products/search. Kiểm tra chữ ký và token.

Quy ước: trả JSON qua orjson; ngày ISO; tiền VND số nguyên; tỷ lệ là phân số (0.12 = 12%); `null` = không xác định.
