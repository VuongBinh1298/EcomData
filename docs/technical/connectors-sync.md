# Connector & sync

## Interface (`connectors/base.py`)
`fetch_orders(since) -> list[NormOrder]`, `fetch_settlements(since) -> list[NormSettlement]`, `refresh_token()`; tuỳ chọn (mặc định `[]`): `fetch_traffic(start,end)`, `fetch_products()`, `fetch_ads(start,end)`, `fetch_wallet(since,until)` (giao dịch ví: Shopee wallet, TikTok withdrawals, Lazada finance transactions + payout); `fetch_pending()` + `pending_source` (`api`: Shopee income_detail Pending, TikTok orders/unsettled; `orders`: ước tính từ đơn, Lazada); `wallet_overlap_days` (Shopee 2, TikTok 7, Lazada 14) = số ngày lấy lại để cập nhật trạng thái.
Chọn nguồn từng sàn: `{TIKTOK,SHOPEE,LAZADA}_SOURCE = mock | live | off` (`registry.get()`; `registry.reset()` khi đổi key).

Trạng thái 2026-12-10: TikTok = `live` (production, shop thật đã uỷ quyền). Shopee, Lazada = `off` cho tới khi có API thật. Sandbox và mock không được dùng để tính số liệu; dữ liệu sandbox/mock cũ đã xoá khỏi DB.

| Connector | Ký request | Trạng thái |
|---|---|---|
| tiktok.py | HMAC-SHA256(app_secret + path + params sắp xếp + body + app_secret), API 202309/202405/202502 | Chạy qua sandbox giả lập; chưa thử production |
| shopee.py | HMAC-SHA256(partner_id + path + ts + access_token + shop_id), v2; ads `get_all_cpc_ads_daily_performance` (DD-MM-YYYY), item base/extra info | Viết theo tài liệu, **chưa kiểm chứng** |
| lazada.py | HMAC-SHA256 trên path + params sắp xếp (hex upper) | Chưa kiểm chứng; phí chưa tách |
| mock.py | — | Dữ liệu giả có mùa vụ (thứ, ngày đôi), huỷ/hoàn, phí; TRAFFIC_MIX, ADS_PROFILE, STOCK_DAYS. TikTok mock không sinh ads |
| tiktok_ads.py | Header `Access-Token`, Marketing API v1.3 | report/integrated BASIC, gmv_max/report, discovery/trending_list, gmv_max/bid/recommend; 6h/lần; cần token + advertiser_id. **Breakdown** (`sync_breakdown`): report/integrated BASIC `AUCTION_AD` theo campaign_id + ad_id + ngày; gmv_max/report theo campaign_id + ngày; tên từ campaign/get và ad/get → `ad_perf_daily`. Lỗi breakdown chỉ ghi log, không chặn phần ngày. **Video GMV Max** (`sync_gmvmax_videos`): gmv_max/report cấp campaign_id → item_group_id (cấp sản phẩm) → item_id (video) với 17 metric (xem kpi-formulas), tích luỹ cửa sổ 30 ngày → `gmvmax_video`. Đã xác minh metric và tham số bằng connector TikTok for Business (chỉ đọc, 10/12/2026). BASIC chưa xác minh với API thật. **Video GMV Max theo ngày** (`run_gmvmax_daily`, job 07:00 mỗi ngày): `item_id` + `stat_time_day` (đã xác minh bằng connector, chỉ đọc), chia đoạn 30 ngày; kéo 3 ngày gần nhất (hôm qua và 2 ngày trước để bắt đơn ghi nhận muộn); lần đầu (bảng rỗng) backfill từ 01/11/2026 → `gmvmax_video_daily`. Tiêu đề bản theo ngày có lúc trống nên không ghi đè. Chạy tay: `POST /api/admin/gmvmax/sync`. Bỏ qua khi chưa có token/Store ID |

Test vector ký: `tests/test_signing.py` — sửa hàm sign phải giữ test pass.

## Trạng thái kết nối (`connections.py`)
`connection_states()` (trong `GET /api/status` → `connections`) phân loại từng sàn chỉ từ `{p}_SOURCE`, token và `sync_logs` của nguồn live sau `authorized_at` (không gọi sàn): `off` / `mock` / `pending` (chưa sync lần nào) / `connected` (sync ok trong vòng max(30 phút, 3 chu kỳ)) / `failed` (chưa từng sync ok: thiếu token hoặc lỗi ngay) / `lost` (đã từng ok nhưng lần gần nhất lỗi, hoặc quá hạn không ok). Chỉ đọc, không ảnh hưởng sync.

## Pipeline (`sync.py`)
1. `sync_platform(p, since=None)`: watermark = `window_to` của lần sync `ok` gần nhất − 5 phút (lần đầu live: `history_days`). Với source `live`, chỉ tính các lần sync bắt đầu **sau** `authorized_at` của credential (lần sync sandbox/mock trước đó không được che lịch sử thật). `since` truyền tay = backfill. Upsert `ON CONFLICT (platform, order_id)`. Ghi `sync_logs`.
2. `_sync_extras`: traffic 4 ngày gần nhất (lần đầu 120 ngày) → `traffic_daily`; sản phẩm → `product_snapshot`; ads → `ad_spend` (chỉ ghi đè `api|mock`). Ví (`_sync_wallet`) → `wallet_transactions`, từ giao dịch mới nhất đã lưu − `wallet_overlap_days` (lần đầu `history_days`), upsert theo `(platform, transaction_id)`. Sau đó `_sync_pending` → thay `pending_funds` của sàn + chốt `money_daily` hôm nay. Lỗi → `entry.error = "enrichment: ..."`, không fail.
3. `tiktok_ads.sync()` nếu `enabled()`; marker `_tiktok_ads_sync` chặn < 6h.
4. `cache.bump_version()` → `warm_cache()`.
Token live: `_live_token` đọc/refresh trong bảng `credentials`.

## Thêm sàn / nguồn mới
Connector mới kế thừa base, map trạng thái về bộ chuẩn, test ký → đăng ký trong registry → thêm `*_SOURCE` + key vào `config` và `runtime_config.FIELDS` → mock tương ứng → docs.

## Thống kê chỉ tính nguồn đã kết nối
`analytics/service.frames()` chỉ nạp orders/items/settlements/ads/traffic/snapshot của các sàn có `{p}_SOURCE = live` (`connected_platforms()`). Sàn mock/off vẫn sync để test nhưng không vào KPI, dashboard, forecast, strategy.

## Shopee: kết nối shop (2026-12-11)
- Shopee Console → App: **Redirect URL Domain** = `https://smilenutsdata.com`; **Live Push URL** = `https://smilenutsdata.com/api/shopee/push` (trả 200 body rỗng; chữ ký `HMAC-SHA256(partner_key, url|body)` chỉ được ghi log).
- Uỷ quyền Shopee: nên bấm **Kết nối** trong app (`/oauth/shopee/start`, redirect = `/oauth/shopee/callback`). Nếu uỷ quyền từ nút *Authorize* trong Shopee Console, Shopee trả về trang chủ `/?code=…&shop_id=…`; nginx (`location = /`) tự 302 sang `/oauth/shopee/callback` để đổi code (code sống 10 phút, dùng 1 lần; cần đang đăng nhập admin).
- Nhập Partner ID + Partner Key ở Cấu hình → admin mở `https://smilenutsdata.com/oauth/shopee/start` → đăng nhập shop Shopee → callback đổi `code` lấy token, lưu `credentials.shopee` (`extra.shop_id`, `shop_name`, `authorized_at`).
- Trạng thái: `GET /api/admin/oauth/shopee/status`. Sau đó đặt `SHOPEE_SOURCE=live`.

## Lazada: kết nối shop (2026-12-11)
- Lazada Open Platform → App Console → app: **Callback URL** = `https://smilenutsdata.com/oauth/lazada/callback` (phải khớp chính xác).
- Nhập App Key + App Secret ở Cấu hình → admin mở `https://smilenutsdata.com/oauth/lazada/start` → đăng nhập Seller Center Lazada → callback đổi `code` lấy token, lưu `credentials.lazada`. Trạng thái: `GET /api/admin/oauth/lazada/status`. Sau đó `LAZADA_SOURCE=live`.

## TikTok Ads (Marketing API): kết nối (2026-12-11)
- business-api.tiktok.com → app → **Advertiser redirect URL** = `https://smilenutsdata.com/oauth/tiktok-ads/callback`. Quyền chỉ đọc (Ad Account, Reporting, GMV Max).
- Cấu hình → TikTok Ads: nhập App ID + App Secret → admin mở `https://smilenutsdata.com/oauth/tiktok-ads/start` → chọn tài khoản quảng cáo → callback lưu token, advertiser_id (giữ cái đang cấu hình nếu có trong danh sách), store_id GMV Max (từ `/gmv_max/store/list/` nếu chỉ có 1 store; lỗi thì giữ giá trị cũ) → chạy `tiktok_ads.sync(force=True)` ở nền.
- Trạng thái: `GET /api/admin/oauth/tiktok-ads/status` (`gmv_max_enabled` = có token + store_id).
