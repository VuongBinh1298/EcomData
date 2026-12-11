# Công thức KPI (nguồn duy nhất: `backend/app/analytics/core.py`)

Đơn vị phân tích = **dòng hàng** (`fact_lines`). Phí cấp đơn được phân bổ theo `share = line_gross / gross_amount`.
Ngày của đơn = `created_at` đổi sang `Asia/Ho_Chi_Minh`.

| Chỉ số | Công thức |
|---|---|
| line_gross | quantity × unit_price |
| GMV (headline, ROAS, biểu đồ theo ngày, theo sàn) | **TikTok Shop Performance API** (`traffic_daily`, tổng gmv các loại nội dung LIVE/VIDEO/PRODUCT_CARD). Theo từng ngày: ngày có gmv > 0 dùng Shop Performance; ngày TikTok chưa công bố (gmv = 0, thường là hôm nay và hôm qua) dùng **GMV người mua trả** = giá sản phẩm − giảm giá người bán − giảm giá sàn + phí ship người mua trả (= `sub_total` + ship người mua trả trên TikTok, khớp số realtime của Seller Center), chỉ đơn không hủy, không hoàn. `gmv_source` = shop_performance / orders / mixed; giao diện ghi "tạm tính" khi không phải shop_performance. Sync lấy Shop Performance đến hôm nay. |
| GMV theo đơn (nội bộ) | line_gross, = 0 nếu đơn CANCELLED (đơn hoàn vẫn tính GMV). Dùng cho đơn, DT thuần, lợi nhuận, AOV, SKU |
| valid | không CANCELLED và không RETURNED |
| DT thuần (net_revenue) | valid × (line_gross − share × seller_discount) |
| Phí sàn | valid × share × (commission_fee + transaction_fee + service_fee) |
| Ship người bán | không huỷ × share × shipping_fee_seller |
| Giá vốn (cogs) | valid × quantity × cost_price (thiếu = 0) |
| Mất do hoàn | RETURNED × share × max(−settle_amount, 0) |
| LN trước ads (profit) | DT thuần − phí sàn − ship − giá vốn − mất do hoàn |
| Phí sàn tạm tính (provisional) | Đơn chưa quyết toán (không có dòng settlement): hoa hồng và phí dịch vụ = tỷ lệ thực tế của dòng đã quyết toán × DT thuần của dòng. Hiển thị là "Phí sàn tạm tính" trên Tổng quan |
| Đơn | số đơn không huỷ |
| AOV | GMV / đơn |
| Biên (margin) | profit / net_revenue |
| Tỷ lệ huỷ | đơn huỷ / tổng đơn |
| Tỷ lệ hoàn | đơn hoàn / đơn không huỷ |
| Ads | tổng `ad_spend.amount` trong kỳ |
| Chi phí hàng mẫu | đơn không doanh thu (gross = 0, gửi mẫu KOC): phí COD/ship/sàn (dòng đối soát âm) + giá cost. Đã nằm trong profit; hiển thị riêng để theo dõi. Phí chia đều cho các dòng của đơn |
| LN ròng | profit (đã trừ mọi chi phí đơn, gồm giá cost và chi phí hàng mẫu) − ads |
| Biên ròng | LN ròng / DT thuần |
| ROAS tổng | GMV (Shop Performance) / tất cả ads. Ads = `ad_spend.amount` = chi tiêu BASIC (chiến dịch không phải GMV Max, ví dụ tương tác/xem video) + chi phí GMV Max, theo ngày, không tách sản phẩm |
| ROAS GMV Max | doanh thu GMV Max (`attributed_gmv`) / chi phí GMV Max (`ad_spend.gmvmax_cost`) |
| ROAS quy cho ads | attributed_gmv / ads (chỉ khi nền tảng trả attribution) |
| Tăng trưởng | (kỳ này − kỳ trước) / kỳ trước; kỳ trước = cùng độ dài liền trước |

Trạng thái đơn chuẩn hoá: `UNPAID, PENDING, SHIPPED, DELIVERED, COMPLETED, CANCELLED, RETURNED` (map từ từng sàn trong connector).

Phân loại sản phẩm: **ABC** theo DT thuần luỹ kế (A: phần trước mốc 80%, B ≤ 95%, C còn lại). **BCG**: tăng trưởng ≥ trung vị × tỷ trọng GMV ≥ trung vị → Star / Cash cow / Question mark / Dog.

## Phân tích Ads (channel)
- Channel = loại chiến dịch TikTok. GMV Max: chi = `ad_spend.gmvmax_cost`, doanh thu = `attributed_gmv` (chỉ ngày có chi GMV Max). BASIC: chi = `amount − gmvmax_cost`, impressions, clicks.
- ROAS GMV Max = doanh thu GMV Max / chi GMV Max. CTR = clicks / impressions. CPC = chi / clicks. CPM = chi / impressions × 1000.
- BASIC không có doanh thu trong dữ liệu API đã lưu, nên không tính ROAS BASIC.
- Ngưỡng đề xuất (trong `core.py`): ROAS < `min_roas` (cảnh báo); ROAS ≥ 1,5 × `min_roas` (tích cực); so 7 ngày gần nhất với 7 ngày trước, giảm > 25% (cần ≥ 14 ngày); có ngày chi GMV Max nhưng doanh thu = 0; chi BASIC ≥ 20% tổng chi; CTR < 1% khi ≥ 1.000 impressions.
- Độ tin cậy: cao khi ≥ 7 ngày có chi, trung bình khi ≥ 3 ngày, thấp khi ít hơn.

## Campaign và video (`analytics/core.ad_breakdown`)
- Nguồn GMV Max: `ad_perf_daily` (campaign theo ngày, `gmv_max/report` cấp campaign_id + stat_time_day). **Video GMV Max** lấy từ bảng `gmvmax_video`: `gmv_max/report` cấp `item_id`, lọc theo `campaign_ids` + `item_group_ids` (lấy từ cấp `item_group_id`), tích luỹ 30 ngày gần nhất. Đã xác minh đọc được bằng connector TikTok for Business (chỉ đọc) ngày 10/12/2026.
- **Chỉ hiển thị chỉ số API trả về** (GMV Max video): tên video (`title`), tài khoản đăng (`tt_account_name`), trạng thái giao (`creative_delivery_status`), `cost`, `gross_revenue`, `orders`, `roi`, `cost_per_order`, `product_impressions`, `product_clicks`, `product_click_rate`, `ad_click_rate`, `ad_conversion_rate`, `ad_video_view_rate_2s/6s/p100` (API trả %, lưu /100). Bỏ qua dòng `PRODUCT_CARD` (`shop_content_type`).
- Trạng thái video GMV Max: chi < 20.000đ → `chưa đủ dữ liệu`; chi > 0 mà doanh thu = 0 → `lỗ`; ROI < target → `dưới target`; còn lại `đạt`.
- Với BASIC, CTR/CPC/CPM và tỷ lệ xem 2s/6s là phép chia giữa các trường API trả về (ghi rõ, không ước tính).
- Chỉ số BASIC: CTR = clicks / impressions; CPC = chi / clicks; **Xem 2s** = video đạt 2 giây / lượt xem video; **Xem 6s** = video đạt 6 giây / lượt xem video. Chỉ số GMV Max: ROI do API trả (= doanh thu / chi).
- Trạng thái, theo thứ tự: GMV Max — chi > 0 mà doanh thu = 0 → `lỗ`; ROAS < target → `dưới target`; ≥ target → `đạt`. BASIC — impressions < 1.000 → `chưa đủ dữ liệu`; chi > 0 mà chuyển đổi = 0 → `chưa chuyển đổi`; CTR < 1% → `CTR thấp`; còn lại → `ổn`.
- Tên metric BASIC (`video_watched_2s`, `conversion`…) chưa xác minh với API thật (chưa có token); metric GMV Max đã xác minh. Xem `technical/connectors-sync.md`.

## So trước/sau điều chỉnh (`analytics/core.video_before_after`)
- Mốc = ngày người dùng ghi điều chỉnh. Trước = 7 ngày trước mốc; sau = ngày mốc và 6 ngày sau (chỉ tính ngày đã đủ, đến hôm qua).
- ROI gộp = tổng doanh thu / tổng chi trong cửa sổ (không lấy trung bình ROI theo ngày).
- Chỉ kết luận khi `ready` (≥ 5 ngày sau mốc). Mẫu nhỏ: chi trước hoặc sau < 20.000đ. Kết luận: `cải thiện` (ROI sau > trước), `xấu đi`, `không đổi`.
- Dữ liệu từ `gmvmax_video_daily` (API theo ngày). Ngày đăng video và tỷ lệ xem 50% không có trong dữ liệu theo ngày.

## Theo dõi ads (`analytics/core.ads_monitor`, `analytics/ads_watch.py`)
- Mốc thời gian: **7 ngày gần nhất** = hôm nay−7 … hôm nay−1; **7 ngày trước** = hôm nay−14 … hôm nay−8; **hôm qua** = hôm nay−1 (ngày đã đủ dữ liệu, không dùng ngày hôm nay); **trung bình 7 ngày trước hôm qua** = hôm nay−8 … hôm nay−2.
- Mỗi channel tính riêng (không gộp). Chỉ số: chi, doanh thu, ROAS, impressions, clicks, CTR, CPC, CPM như trên.
- Target: ROAS GMV Max = `min_roas` (Cấu hình); CTR BASIC = 1% (`ADS_CTR_MIN`, chỉ khi ≥ 1.000 impressions **và** có clicks). Kế hoạch tháng chưa có ngân sách ads nên không có target chi.
- Cảnh báo (hằng số trong `core.py`: `MONITOR_WEEK_DROP` = 25%, `MONITOR_DAY_DROP` = 50%, `MONITOR_STALE_DAYS` = 2):
  - GMV Max: ROAS 7 ngày giảm > 25% so với 7 ngày trước (warning); ROAS 7 ngày < target (danger); ROAS hôm qua < 50% trung bình 7 ngày trước (danger); hôm qua có chi nhưng doanh thu = 0 (warning).
  - BASIC: CTR 7 ngày giảm > 25% (warning, khi có clicks ở cả hai kỳ); CTR 7 ngày < 1% với ≥ 1.000 impressions (warning); impressions hôm qua < 50% trung bình/ngày 7 ngày trước khi trung bình ≥ 1.000 (warning, ghi kèm chi hôm qua); CTR hôm qua < 50% trung bình (warning).
  - Chung: không có dữ liệu 14 ngày (info); dữ liệu ads TikTok cũ hơn 2 ngày so với hôm nay (warning).
- Lưu sự kiện (bảng `ads_events`): cảnh báo cùng luật tối đa 1 lần/24h; báo cáo so sánh tuần lập khi đã quá 2 ngày từ báo cáo gần nhất. Chạy sau mỗi sync; lỗi không làm hỏng sync.
