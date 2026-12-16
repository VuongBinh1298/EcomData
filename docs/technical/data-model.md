# Data model (`backend/app/models.py`)

| Bảng | Khoá | Nội dung |
|---|---|---|
| orders | platform + order_id | status chuẩn hoá, created/updated/delivered_at, gross_amount, seller_discount, commission/transaction/service fee, shipping_fee_seller, escrow_amount, buyer_id |
| order_items | platform + order_id + line | sku, name, quantity, unit_price |
| settlements | platform + order_id (+ txn) | amount, settled_at |
| wallet_transactions | platform + transaction_id | created_at, transaction_type, tab_type (nhóm tab Seller Center), money_flow, status, amount (có dấu), balance_after, order_id, description. Mọi giao dịch ví 3 sàn (rút tiền, nạp QC, phí, payout Lazada). transaction_id: Shopee/TikTok = id API; Lazada = `transaction_number:fee_type` hoặc `payout:<statement_number>`. balance_after chỉ Shopee |
| pending_funds | id (thay toàn bộ theo sàn mỗi sync) | platform, ref_id, order_id, stage, amount, api_status, order_status, order_created_at, estimated, fetched_at — tiền chưa về ví |
| money_daily | day + platform + stage | amount, items — chốt Dòng tiền tổng theo ngày |
| product_costs | sku (= barcode) | cost_price |
| product_cost_alias | alias_sku (mã cũ trước tháng 12) | sku (barcode) |
| ad_spend | day + platform | amount, attributed_gmv, impressions, clicks, source (manual / api / mock / import) |
| credentials | platform | access/refresh token, hết hạn (token tự refresh) |
| sync_logs | id | platform, started/finished, counts, watermark, error |
| ad_perf_daily | day + channel + campaign_id + ad_id | campaign_name, ad_name, spend, revenue, orders, impressions, clicks, conversions, video_views, video_2s, video_6s, source (ad_id rỗng = cấp campaign, GMV Max) |
| gmvmax_video | window_start + window_end + campaign_id + item_id | title, creator, content_type, delivery_status, cost, orders, gross_revenue, roi, cost_per_order, product_impressions/clicks/click_rate, ad_click_rate, ad_conversion_rate, view_2s/6s/p100_rate (tỷ lệ 0–1), synced_at. Số liệu tích luỹ theo cửa sổ, không theo ngày |
| gmvmax_video_daily | day + campaign_id + item_id | title (giữ tiêu đề đã có), creator, content_type, delivery_status, cost, orders, gross_revenue, roi, cost_per_order, product_impressions/clicks. Lưu vĩnh viễn, không theo cửa sổ lăn |
| ad_change_events | id | day, note, created_by, created_at. Mốc điều chỉnh do người dùng ghi để so trước/sau |
| ads_events | id | created_at, kind (alert / report), channel, key, level, title, detail, payload (JSON) — nhật ký theo dõi ads, giữ để xem lại lịch sử |
| users | id | username, role (admin/seller), password_hash (scrypt), active |
| user_sessions | token hash | user_id, expires_at |
| app_settings | key | value (secret = Fernet), updated_by |
| target_plans | month | plan JSON |
| traffic_daily | platform + day + source | gmv, impressions, page_views, visitors, buyers |
| product_snapshot | platform + sku | name, price, stock, views_30d, rating, updated_at |
| market_signals | key | data JSON, source, fetched_at |

Migration: `create_all` + `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` trong `db.init_db` (chưa dùng Alembic). Chỉ thay đổi bổ sung.
Quy tắc ad_spend: sync chỉ ghi đè dòng `source in (api, mock)`; `manual` không bao giờ bị ghi đè.
