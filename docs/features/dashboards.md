# Các trang báo cáo

## Tổng quan (`/`)
- 4 thẻ **Hero** (KPI quan trọng nhất cho seller): GMV, Lợi nhuận ròng (sau ads), Biên ròng, ROAS — kèm % so kỳ trước và badge trạng thái theo ngưỡng.
- KPI phụ: DT thuần, đơn, AOV, huỷ, hoàn, **ROAS GMV Max** (doanh thu GMV Max / chi phí GMV Max), chi phí ads.
- Bảng **ROAS theo ngày**: GMV, tổng ads, ROAS tổng, ads GMV Max, ROAS GMV Max từng ngày (`overview.roas_daily`).
- Biểu đồ GMV theo ngày theo sàn (range riêng), bảng theo sàn, **gợi ý tự động** (`insights`: biên thấp, hoàn cao, tiền quá hạn, bất thường dự báo).
- Thanh trạng thái: lần sync kế tiếp, nguồn dữ liệu từng sàn (mock/live).

## Hiệu suất sản phẩm (`/products`)
Bảng SKU: GMV, SL, LN, biên, tăng trưởng vs kỳ trước, huỷ/hoàn, nhãn **ABC**, nhóm **BCG**, GMV theo sàn. Sort/filter.

## Dự báo (`/forecast`)
GMV tổng: AutoETS (mùa vụ tuần) + khoảng 80%, horizon 7/14/30/60. Nhu cầu SKU 7/30 ngày (Croston cho SKU bán thưa). Bất thường z-score 28 ngày. `display_start` chỉ đổi phần lịch sử hiển thị.

## Dòng tiền (`/cashflow`)
Nhóm tiền: đã về ví / chờ đối soát / đang giao / mất do hoàn / GMV huỷ. Dự kiến tiền về theo ngày (độ trễ đối soát trung vị từng sàn). Đơn quá hạn chưa về (> trễ + `overdue_grace_days`). Đối soát lệch tiền (escrow vs thực nhận > `mismatch_tolerance_pct`).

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
