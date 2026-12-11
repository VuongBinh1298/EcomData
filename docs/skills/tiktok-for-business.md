# MCP TikTok for Business (connector claude.ai)

- Dữ liệu **thật** (Marketing API), không phải sandbox. Tài khoản ads VND, Asia/Ho_Chi_Minh: `7426297351121420289` "Oh Smile Nutss", `7206542222328627202` "Cty". Store GMV Max: `7495962403621538518`.
- **Chỉ đọc** trừ khi user yêu cầu rõ thay đổi campaign.
- Phần lớn chi tiêu là Product/LIVE GMV Max → chỉ thấy qua `gmv_max_report_get` (dùng `tool_execute`, cần store_id), **không** có trong `report_integrated_get` BASIC.
- Hữu ích cho chiến lược: `discovery/trending_list` (hashtag VN theo ngành), `gmv_max/bid/recommend`, `report_ad_benchmark_get` (chưa dùng). Keyword tool chỉ US.
- Token của connector Claude **không** dùng được trong backend app. App cần token Marketing API riêng → admin nhập ở Cấu hình → TikTok Ads (`tiktok_ads_access_token`, `advertiser_id`, `store_id`).
- Import thủ công khi chưa có token: kéo daily [cost, gross_revenue, orders] → lưu `data/tiktok_ads_<from>_<to>.json` → `bootstrap.seed_market` / `PUT /api/ads` (source `import`, có attributed_gmv). Dữ liệu hiện có: 2026-11-09 → 2026-12-08.
- Cập nhật market signal thủ công: kéo trending/recommend → `PUT /api/admin/market-signals/{key}` hoặc sửa `data/market_signals.json` (chỉ seed key chưa có).
