# Nhật ký quyết định (append-only, mới nhất ở dưới)

| Ngày | Quyết định | Lý do |
|---|---|---|
| 2026-12-09 | Mock trước, FastAPI + React, Docker Engine trong WSL, `~/sales-analytics` | User chưa có API key, muốn demo |
| 2026-12-09 | APScheduler trong process thay Celery; Redis cache theo data version | Đủ cho local, dashboard luôn đọc cache |
| 2026-12-09 | Sandbox TikTok giả lập nội bộ, gọi qua connector thật | TikTok không có sample API công khai; kiểm chứng ký request |
| 2026-12-09 | Ads TikTok import từ MCP TikTok for Business (source `import`) | Token connector Claude không dùng được trong app |
| 2026-12-09 | 2 role, 1 admin chỉ tạo qua CLI | Yêu cầu user: không tạo admin từ UI |
| 2026-12-09 | Secret lưu DB mã hoá Fernet, ghi đè `.env` | Admin nhập key production qua UI |
| 2026-12-09 | Mọi biểu đồ có DateRange riêng; API start/end, kỳ trước cùng độ dài | Yêu cầu user |
| 2026-12-09 | Health tính trên ngày đã trọn, plan JSON theo tháng | So với Masterfile Google Sheet |
| 2026-12-09 | Strategy chỉ dùng phương pháp giải thích được; ROAS biên chặn ≤ ROAS TB × 0.85 | Mock data gây ROAS biên > TB (nội sinh) |
| 2026-12-09 | Không có API thị trường ngành → market_signals nhập tay + TikTok trending | Đã kiểm tra Shopee/TikTok/Lazada/Metric/YouNet |
| 2026-12-09 | Không chạy `tts_open_toolkit setup cc` | Hook ghi log prompt |
| 2026-12-09 | CLAUDE.md + docs/ theo 5 nhóm là nguồn hiểu dự án | Giữ ổn định khi thêm/sửa chức năng |
| 2026-12-09 | OAuth: lỗi TikTok khi lấy shop (105005 thiếu scope) hiện thông báo 400 tiếng Việt thay vì 500 | Admin cần biết phải thêm scope và ủy quyền lại |
| 2026-12-09 | Thống kê chỉ tính sàn có source `live`; sàn mock/off bị loại khỏi frames | Shopee/Lazada chưa kết nối thật không được lẫn vào số liệu |
| 2026-12-09 | Watermark live bỏ qua lần sync trước khi `authorized_at`; có `since` để backfill | Lần sync sandbox gắn nhãn live đã đẩy watermark lên, làm mất đơn cũ của shop thật |
| 2026-12-10 | Bộ chọn khoảng ngày thêm Hôm nay, Hôm qua, Chọn tháng (chọn tháng đặt start/end = đầu/cuối tháng) | User muốn xem nhanh ngày hiện tại và xem theo cả tháng; API không đổi |
| 2026-12-10 | Chỉ dùng dữ liệu thật từ API; xoá toàn bộ đơn/đối soát/traffic/snapshot/sync_logs TikTok sandbox và Shopee/Lazada mock; Shopee/Lazada `off` chờ API | User yêu cầu: sandbox và mock làm sai KPI. Shop TikTok thật uỷ quyền 2026-12-09 07:05 UTC; backfill lại từ API |
| 2026-12-10 | Giá vốn lấy từ Google Sheet "Trang tính1" (cột MÃ SẢN PHẨM → sku, GIÁ COST → cost_price): 119 dòng; bỏ dòng không có mã hoặc cost 0/#N/A/#VALUE!/#REF!. Xoá 12 giá vốn SP001–SP012 tự sinh | Giá vốn phải là số thật do chủ shop nhập; tab "Đề xuất giá mới" (551 dòng) chưa import |
| 2026-12-10 | SKU thống nhất cho cả 3 sàn = barcode. Giá vốn `product_costs.sku` lưu barcode (cột C "Trang tính1"), 120 dòng; bỏ dòng không có barcode hoặc cost 0 | User yêu cầu: chỉ dùng barcode để ghép giá cost. Lần trước khoá theo mã nội bộ là sai |
| 2026-12-10 | Trang Giá vốn dùng barcode làm khoá (nhãn, CSV `barcode,cost_price`); API nhận thêm header `sku` | User yêu cầu: chỉ dùng barcode cho giá vốn để tính lời/lỗ |
| 2026-12-10 | GMV headline/ROAS/biểu đồ GMV lấy từ TikTok Shop Performance API; đơn vẫn dùng cho lợi nhuận, AOV, SKU. Ads = BASIC + GMV Max theo ngày (đã nhập 09/12) | User xác nhận Shop Performance là số đúng; ngày 08/12 đơn tạo 19,06tr khác 11,94tr do định nghĩa |
| 2026-12-10 | Giá vốn: đơn từ 01/12 khớp theo barcode; đơn trước đó khớp barcode hoặc mã cũ qua `product_cost_alias` (130 mã từ sheet) | User: tháng 12 đã đổi sang barcode, tháng trước đồng bộ cả barcode và mã cũ |
| 2026-12-10 | Ngày TikTok chưa công bố Shop Performance: GMV tạm tính = đơn thành công (không hủy, không hoàn), có nhãn "tạm tính"; sync lấy Shop Performance đến hôm nay | User đồng ý: số realtime nhưng phải ghi rõ là tạm tính |
| 2026-12-10 | GMV tạm tính (ngày chưa có Shop Performance) = tiền người mua trả (giá sau giảm giá người bán & sàn + phí ship người mua trả), bỏ hủy/hoàn | Seller Center realtime hiện 988.450đ cho 10/12 (11 đơn), khớp đúng công thức này |
| 2026-12-10 | Hai ROAS: ROAS tổng = GMV shop / toàn bộ ads (BASIC + GMV Max); ROAS GMV Max = doanh thu GMV Max / chi phí GMV Max (cột `ad_spend.gmvmax_cost`) | User chọn mẫu số gồm mọi chi phí ads; BASIC không chứa chiến dịch GMV Max (đã kiểm tra theo ID chiến dịch) |
| 2026-12-10 | Đơn chưa quyết toán: ước tính hoa hồng + phí dịch vụ theo tỷ lệ của đơn đã quyết toán, đánh dấu tạm tính; trước đây bằng 0 nên LN bị thổi phồng (8/12 LN ròng 7,8tr → 0,49tr) | Đơn 6/12 trở đi chưa có phí nào trong DB; TikTok chỉ trả phí khi quyết toán |
| 2026-12-10 | Đơn mẫu KOC (gross = 0): phí ship/COD tính vào chi phí hàng mẫu, không ghi trùng vào phí dịch vụ; chia phí cho dòng hàng (trước đây share = 0 nên bị mất); LN ròng = profit (đã trừ giá cost, phí) − ads | User xác nhận đơn âm là hàng mẫu KOC |
| 2026-12-10 | Alias mã cũ hàng mẫu → barcode: NKTZI150→8935319207210, CLNCHG500→8935319202376 (user xác nhận, bổ sung cho CRKCLTI60G, TDKBGTZ120) | Đơn mẫu trước 12/12 dùng mã cũ, cost tính qua alias |
| 2026-12-10 | Combo SKU `CB-<barcode>-<n>`: cost = n × cost(barcode); tách barcode và số lượng khi tính giá vốn | User xác nhận quy tắc barcode combo |
| 2026-12-10 | Combo cũ 2BTHT100, 5BTHT100, 2BRBKHT100, 2HTHMTCTI160 (và 5BRBKHT100, 5HTHMTCTI160) đã ngừng dùng: không cần cost, không cần mapping | User xác nhận; đơn cuối cùng tháng 8–11/2026, không có đơn tháng 12 |
| 2026-12-10 | Combo cũ `<n><mã cũ>` (2BRBKHT100, 2BTHT100, …): cost = n × cost(mã cũ qua alias). Chỉ áp dụng khi mã cũ có trong alias, tránh nhầm mã như 2SANWANST | User xác nhận; thay thế quyết định bỏ qua combo cũ trước đó |
| 2026-12-10 | Thêm trang Phân tích Ads (`/ads`): channel GMV Max và BASIC, đề xuất theo rule; xoá 240 dòng ad_spend mock của Shopee/Lazada | Quy tắc không dùng mock; trang chỉ dùng dữ liệu API đã lưu |
| 2026-12-10 | Trang Ads theo dõi channel: chuyển channel bằng nút, không gộp; so sánh 7 ngày với 7 ngày trước và target (ROAS = min_roas, CTR 1%); cảnh báo giảm bất thường ngay sau sync (tối đa 1 lần/24h mỗi luật); báo cáo 2 ngày lưu bảng `ads_events` | User yêu cầu theo dõi liên tục 10 phút và báo ngay khi giảm bất thường. CTR không đánh giá khi BASIC không có clicks |
| 2026-12-10 | Ads TikTok: đồng bộ theo campaign và video (ad) từ TikTok Marketing API vào `ad_perf_daily`; trang Ads có bảng campaign → video; phân tích chuyển xuống cuối trang | User chọn lấy số từ API (không import file); GMV Max chỉ có cấp campaign trong báo cáo đã biết |
| 2026-12-10 | Video GMV Max lấy từ API (`gmv_max/report` cấp item_id, lọc theo campaign + item_group), số liệu tích luỹ 30 ngày trong bảng `gmvmax_video`; chỉ hiển thị chỉ số API trả về (bỏ CPA tự tính) | Xác minh bằng connector TikTok for Business (chỉ đọc): có đủ tài khoản đăng, chi, ROI, tỷ lệ xem. User yêu cầu chỉ dùng số liệu API |
| 2026-12-10 | Video GMV Max lưu theo ngày (`gmvmax_video_daily`), job 07:00 mỗi ngày kéo 3 ngày gần nhất, backfill từ 01/11; so trước/sau mốc điều chỉnh (7 ngày/7 ngày, kết luận khi ≥ 5 ngày sau) | Đánh giá hiệu suất hằng ngày, điều chỉnh sau 5–7 ngày; cửa sổ 30 ngày lăn làm sai so sánh trước/sau |
| 2026-12-11 | Thông báo trạng thái kết nối API từng sàn: dòng trạng thái dưới sidebar + banner đỏ khi `failed`/`lost`; phân loại từ sync_logs, không gọi sàn thêm | User yêu cầu biết ngay khi kết nối thất bại hoặc mất kết nối. Shopee hiện `off` nên chỉ hiện 'chưa kết nối' |
| 2026-12-11 | Thêm `app/api/shopee.py`: Live Push `POST /api/shopee/push` (công khai, luôn 200 body rỗng, chỉ ghi log) và uỷ quyền shop `/oauth/shopee/start` → `/oauth/shopee/callback` (admin), lưu token + `shop_id` vào `credentials` (thắng `.env`) | Shopee Console không verify được Live Push URL vì server chưa có endpoint; cần OAuth để lấy token shop |
| 2026-12-11 | Thêm `app/api/lazada.py`: uỷ quyền seller `/oauth/lazada/start` → `/oauth/lazada/callback` (admin) gọi `/auth/token/create`, lưu token vào `credentials.lazada` | Lazada access token hết hạn sau vài ngày; nhập tay không bền, cần OAuth để app tự refresh |
| 2026-12-11 | Thêm OAuth TikTok Marketing API (`app/api/tiktok_ads_oauth.py`): `/oauth/tiktok-ads/start` → callback đổi `auth_code` lấy token dài hạn, lưu token/advertiser/store qua `runtime_config` (mã hoá), rồi đồng bộ ads ngay. Thêm cấu hình `tiktok_ads_app_id`, `tiktok_ads_app_secret` | Trước đây phải tự gọi API đổi mã và dán token; GMV Max chỉ lấy được khi có token Marketing API + store_id |
| 2026-12-12 | Gỡ trang `/forecast` (tab Dự báo) khỏi sidebar, route và `pages/Forecast.tsx`; giữ `/api/forecast` vì Tổng quan (insights), Đề xuất chiến lược vẫn dùng | User yêu cầu bỏ tab; logic dự báo vẫn cần cho insights và chiến lược |
| 2026-12-11 | Tự động deploy bằng systemd timer kéo `origin/main` mỗi phút (`deploy/auto-deploy.sh`), có test + rollback | Không cần cấu hình webhook/secret trên GitHub; cập nhật lên server ≤ 2 phút sau push |
| 2026-12-16 | nginx: `/?…&shop_id=…` → 302 `/oauth/shopee/callback` | Uỷ quyền từ Shopee Console redirect về trang chủ (SPA bỏ qua `code`) nên chưa từng lấy được access/refresh token |
| 2026-12-16 | Shopee `fetch_settlements` chia cửa sổ 14 ngày | `get_wallet_transaction_list` từ chối khoảng ≥15 ngày → lượt sync đầu (backfill 180 ngày) lỗi và bỏ toàn bộ đơn đã lấy |
| 2026-12-16 | Shopee `fetch_ads` chia cửa sổ 28 ngày | `get_all_cpc_ads_daily_performance` từ chối khoảng > 1 tháng (enrichment ads lỗi) |
| 2026-12-16 | Thêm bảng `wallet_transactions` + trang `/wallet` (Ví Shopee): lưu mọi giao dịch ví từ `get_wallet_transaction_list` | `settlements` chỉ giữ dòng gắn đơn nên mất nạp QC, điều chỉnh, rút tiền và số dư; user cần xem Dòng tiền ví như Seller Center |
| 2026-12-16 | Mở rộng `/wallet` thành "Ví sàn" cho TikTok (`finance/withdrawals`) và Lazada (`transaction/details` + `payout/status`); giao dịch FAILED/CANCELLED không cộng vào tổng | User cần dòng tiền ví cả 3 sàn; TikTok/Lazada không có số dư theo giao dịch nên chỉ Shopee hiện số dư |
