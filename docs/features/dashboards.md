# Các trang báo cáo

## Tổng quan (`/`)
Thanh chip **Tổng · TikTok · Shopee · Lazada** ở đầu trang: chọn Tổng là số toàn shop; chọn một sàn thì các số headline, ads, đơn, phễu, bảng và gợi ý chỉ lấy đơn/ads/traffic của sàn đó (`?platform=`). Sàn chưa `live` (chưa kết nối API) bị khoá và ghi chú "chưa kết nối". Hero kế hoạch chỉ hiện ở chế độ Tổng (kế hoạch là của cả shop); thẻ tiền về ví theo sàn (`/cashflow?platform=`). Biểu đồ GMV theo sàn luôn hiện đủ các sàn.
Bố cục theo mẫu PDF "E-commerce dashboard"; màu và token giữ nguyên của app (`PF_COLOR`, nền sáng/tối theo hệ thống). Chỉ hiện phần tính được từ dữ liệu thật; phần thiếu dữ liệu (ví dụ không có traffic, không có clicks) bị bỏ, cột không có dữ liệu trong bảng cũng bị bỏ.
1. **Kế hoạch & tiền về ví**: thẻ Hero GMV vs kế hoạch (`/health-check`) và Tiền chờ về ví (`/cashflow`).
2. **Sales** (GMV, sparkline theo ngày; footer: tỷ lệ chuyển đổi, visitors, AOV) · **ROI** (ROAS tổng, sparkline ROAS theo ngày; footer: lợi nhuận ròng, Blended CAC, Blended ACOS).
3. **Store** (khách, đơn, khách mới; donut + bảng khách mới/quay lại) · **Ad spend** (tổng ads, donut theo sàn, bảng theo sàn: chi tiêu, % Δ, clicks, impressions, CTR, CPC, CPM).
4. **Traffic & phễu** (TikTok shop funnel: impressions → lượt xem → visitors → buyers, CVR) · **Nguồn traffic** (bảng theo nguồn LIVE / VIDEO / PRODUCT_CARD).
5. Biểu đồ **GMV theo ngày, theo sàn** (range riêng) · **Chi tiêu ads và GMV theo ngày** (GMV nét liền, ads nét đứt).
6. **Summary: chi tiêu ads theo ngày** (tổng và theo sàn; ghi ngày ads mới nhất `ads_last_day`. Ads đang import từ file nên ngày sau đó chưa có dòng) · bảng **ROAS theo ngày**.
7. **Hiệu suất theo sàn** (chỉ sàn đã kết nối API và có đơn trong kỳ; Lazada/Shopee đang `off` nên không hiện) · **Gợi ý & cảnh báo**: chỉ cảnh báo đơn hàng và tiền về — đơn quá hạn chưa về ví, đơn tiền về lệch so với dự kiến, tỷ lệ hoàn một sàn tăng mạnh. Đã bỏ cảnh báo sản phẩm và dự báo (`core.insights`).
Công thức (đều trong `analytics/core.py`, `dashboard_extra`):
- Khách: buyer có đơn hợp lệ (có `buyer_id`, không huỷ/hoàn). Khách mới = đơn đầu tiên trong toàn bộ lịch sử đã đồng bộ nằm trong kỳ; còn lại là quay lại. Chỉ đúng trong phạm vi lịch sử đã đồng bộ.
- CVR = buyers / visitors (`traffic_daily`, TikTok shop). Nếu nguồn trả buyers toàn 0 (hiện TikTok shop như vậy) thì CVR và bước buyers bị ẩn. Traffic = visitors cùng bảng.
- CTR = clicks / impressions; CPC = chi tiêu / clicks; CPM = chi tiêu / impressions × 1000 (`ad_spend`). Chỉ tính khi clicks/impressions có đủ mọi ngày chi tiêu của sàn (hiện TikTok chỉ có clicks ở rất ít ngày → ẩn CTR/CPC).
- Khách mới/quay lại chỉ hiện khi lịch sử đơn (từ 2026-01-11 với TikTok) phủ tới trước kỳ so sánh; còn lại chỉ hiện số khách.
- Blended CAC = tổng ads / khách mới; Blended ACOS = tổng ads / GMV.
- Chưa làm vì API không có: sessions GA4, chi tiêu ads theo kênh cho Shopee/Lazada khi chưa có clicks/impressions, email/Klaviyo, social followers, COGS và bảng sản phẩm theo ảnh.
- Thanh trạng thái: lần sync kế tiếp, nguồn dữ liệu từng sàn (mock/live).

## Dòng tiền (`/cashflow`)
Tab con: **Tổng** (mặc định) · từng sàn đã kết nối (`PlatformTabs`); tab sàn gọi `/api/cashflow?platform=<sàn>` (cùng `core.cashflow`, chỉ lọc đơn + settlement của sàn), áp cho cả 3 truy vấn của trang.
Nhóm tiền: đã về ví / chờ đối soát / đang giao / mất do hoàn / GMV huỷ. Dự kiến tiền về theo ngày (độ trễ đối soát trung vị từng sàn). Đơn quá hạn chưa về (> trễ + `overdue_grace_days`). Đối soát lệch tiền (escrow vs thực nhận > `mismatch_tolerance_pct`).

## Ví sàn (`/wallet`)
Tab con: **Tổng** (mặc định) · từng sàn đã kết nối. Tab Tổng gộp giao dịch ví các sàn, **không có số dư** (mỗi sàn một ví, chỉ Shopee có số dư), biểu đồ vào/ra chồng theo sàn (đậm = vào, nhạt = ra + rút), bảng "Theo sàn" thay biểu đồ số dư, thêm cột Sàn ở các bảng. Tab sàn → dòng tiền ví từ API thật, bảng `wallet_transactions`. KPI: tiền vào, tiền ra, rút/chuyển về ngân hàng, số dư đầu/cuối kỳ (chỉ Shopee; sàn khác hiện "Chênh lệch vào − ra" và ghi rõ không có số dư). Biểu đồ vào/ra theo ngày (trên/dưới trục 0, màu của sàn) và số dư cuối ngày (chỉ Shopee), mỗi biểu đồ có DateRange riêng. Bảng theo loại giao dịch và chi tiết (lọc theo chiều tiền, tối đa 500 dòng mới nhất). Mỗi sàn ghi tên API nguồn trên trang.
- Shopee: như Seller Center → Tài chính → Số dư → Dòng tiền (có nạp QC/Xu, điều chỉnh phí, rút tiền, số dư).
- TikTok: `SETTLE` (tiền đối soát vào số dư, đã trừ phí) và `WITHDRAW` (rút về ngân hàng). Không có số dư, không có khoản trừ lẻ.
- Lazada: từng dòng tiền hàng/phí (có `paid` / `Not Paid`) + mỗi kỳ payout là một dòng rút. Không có số dư theo giao dịch.
Công thức: `docs/business/cashflow-pnl.md` → Ví sàn.

## Dòng tiền tổng (`/money`)
Tab con: **Tổng** (mặc định) · từng sàn đã kết nối; tab sàn gọi `/api/money?platform=<sàn>` (chỉ sàn đó: KPI, bảng giai đoạn, biểu đồ, lịch sử, đơn chưa về ví; ẩn cột Tổng/Sàn và legend khi chỉ 1 sàn).
Ảnh chụp tại lượt sync gần nhất: tiền của shop đang nằm ở sàn = **trong ví** + **trong luồng đơn chưa về ví**. KPI: tổng, trong ví, trong luồng đơn, từng sàn. Bảng giai đoạn × sàn (số tiền · số đơn; `~` = ước tính; hover xem cách tính). Biểu đồ tiền theo giai đoạn (bar ngang, chồng theo sàn) và tổng theo ngày từ `money_daily` (có DateRange; lưu từ 16/12/2026). Bảng đơn chưa về ví (lọc giai đoạn, lâu nhất trước, tối đa 500 dòng). Mục "Nguồn số liệu" ghi API/công thức từng sàn. Công thức: `docs/business/cashflow-pnl.md` → Dòng tiền tổng.

## Lời / Lỗ (`/pnl`)
Theo ngày/tuần/tháng & theo sàn: GMV → voucher shop → DT thuần → giá vốn → phí sàn (hoa hồng, thanh toán, dịch vụ) → ship → mất do hoàn → ads → LN ròng.

## Khách hàng (`/customers`)
RFM (quintile) → phân khúc (Champions, Loyal, At risk, Hibernating…) + hành động gợi ý.

## Phân tích Ads (`/ads`)
- **Chuyển channel bằng nút** (TikTok GMV Max, TikTok BASIC; Shopee/Lazada hiện mờ "chưa kết nối"). Mỗi channel là một màn riêng: KPI, biểu đồ chi theo ngày, cảnh báo và so sánh **không gộp chung**.
- **TikTok GMV Max**: chi, doanh thu, ROAS so với target (`min_roas`). **TikTok BASIC**: chi, impressions, CTR, CPC (CTR chỉ đánh giá khi có clicks).
- **So sánh tuần & target**: 7 ngày gần nhất so với 7 ngày trước, kèm trạng thái so với target.
- **Cảnh báo giảm bất thường** (hiện ngay trên trang của channel): ROAS/CTR/lượt hiển thị giảm mạnh so với tuần trước hoặc so với trung bình 7 ngày trước khi hôm qua; chi có nhưng không có doanh thu; dữ liệu ads cũ. Mỗi cảnh báo ghi cách tính, số liệu và đề xuất.
- **Theo dõi liên tục**: kiểm tra chạy sau mỗi lần sync (10 phút). Cảnh báo cùng luật tối đa 1 lần/24h. **Báo cáo so sánh tuần lập mỗi 2 ngày**. Lịch sử cảnh báo/báo cáo 14 ngày hiển thị cuối trang.
- Lưu ý: khi chưa nhập token Marketing API, dữ liệu ads TikTok là số đã nhập/import; cảnh báo chỉ chính xác khi dữ liệu được cập nhật. Trang báo "dữ liệu đến ngày nào". Shopee, Lazada chưa kết nối API nên chưa có dữ liệu ads.
- **Campaign và video (TikTok)**: bảng campaign theo channel; bấm ▸ để xem video. GMV Max: video lấy từ API (cửa sổ 30 ngày, ghi rõ trên trang), hiện tài khoản đăng, chi, doanh thu, ROI, đơn, chỉ số sản phẩm và tỷ lệ xem. BASIC: từng ad, chi, impressions, clicks, CTR, CPC, chuyển đổi, xem 2s/6s. Chỉ hiển thị chỉ số API trả về. Số liệu lấy từ TikTok Marketing API (`technical/connectors-sync.md`).
- **So sánh trước/sau điều chỉnh (GMV Max)**: ghi mốc điều chỉnh (ngày + ghi chú), xem ROI từng video 7 ngày trước và 7 ngày sau mốc. Chỉ kết luận khi đủ 5 ngày sau mốc.
- **Thứ tự trang**: KPI → biểu đồ chi theo ngày → campaign/video → phân tích ở cuối (so sánh tuần & target, cảnh báo & đề xuất, lịch sử).
- Chi tiết công thức và ngưỡng: `business/kpi-formulas.md`, mục Campaign/video và Theo dõi ads.
