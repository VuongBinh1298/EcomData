# Dữ liệu thị trường ngành hàng

Kết luận (2026-12-09): **không sàn nào (Shopee, TikTok Shop, Lazada) có API dữ liệu thị trường/ngành/đối thủ.**

| Nguồn | Lấy được | Cách |
|---|---|---|
| TikTok Marketing API | Hashtag trending theo ngành/quốc gia (VN, FOOD_AND_BEVERAGE, 7/30 ngày), gợi ý ngân sách/ROAS GMV Max, ad benchmark (chưa dùng) | Token Marketing API trong Cấu hình → `tiktok_ads.sync()` 6h/lần |
| TikTok Shop Analytics API | Traffic & GMV của **shop mình** theo LIVE/Video/Thẻ | Connector tiktok |
| Metric.vn, YouNet ECI | Quy mô/tăng trưởng ngành con, thị phần, đối thủ | Trả phí, không có API công khai |
| Báo cáo công khai Metric | Tổng TMĐT VN 2025: 429,7 nghìn tỷ (+34,75%); Shopee ~56%; TikTok +69%; Lazada −48% | Nhập tay `market_signals.ecom_market_vn` |

`data/market_signals.json` (seed): `tiktok_trending_food_vn`, `tiktok_gmv_max_recommend`, `ecom_market_vn`, `calendar_vn`. Admin sửa: `PUT /api/admin/market-signals/{key}`. Khi dữ liệu là snapshot → UI hiển thị ngày cập nhật.
