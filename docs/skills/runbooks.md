# Runbook

## Khởi động lại / kiểm tra
`docker compose ps` · `sudo systemctl status sales-analytics-api` · `curl -s localhost:8000/api/auth/me` (401 = sống).

## Chuyển 1 sàn từ mock/sandbox → production
1. Có key production (TikTok: Partner Center seller custom app; Shopee/Lazada Open Platform).
2. Admin vào Cấu hình: nhập key/secret/token; TikTok: xoá Base URL sandbox (về `https://open-api.tiktokglobalshop.com`), đặt nguồn `live`. Hoặc dùng OAuth exchange.
3. Xoá dữ liệu mock của sàn đó: `DELETE FROM order_items/orders/settlements/traffic_daily/product_snapshot WHERE platform='x'` và `ad_spend WHERE platform='x' AND source='mock'` (`make psql`).
4. `POST /api/admin/sync/run`, xem `/api/admin/sync/logs`; đối chiếu vài đơn với Seller Center; kiểm tra tên trường phí.
5. Ghi kết quả kiểm chứng vào `docs/technical/connectors-sync.md` + DECISIONS.md.

## Kế hoạch tháng mới
Tạo JSON theo `docs/business/health-plan.md` (nguồn: Google Sheet Masterfile) → upload ở Cấu hình hoặc thêm `data/plan_YYYY-MM.json` rồi restart.

## Quên mật khẩu admin
Không có reset qua UI. Đặt lại bằng script Python trong backend dùng `security.hash_password` cập nhật `users` (chạy trên máy, in mật khẩu mới 1 lần, không lưu).

## Mất `APP_SECRET_KEY`
Secret trong `app_settings` không giải mã được → xoá các dòng secret, sinh khoá mới vào `.env`, restart, nhập lại key.
