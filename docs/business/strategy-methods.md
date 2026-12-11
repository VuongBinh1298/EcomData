# Phương pháp đề xuất (`analytics/strategy.py`)
Nguyên tắc: phương pháp chuẩn, giải thích được; mỗi đề xuất mang số liệu gốc, `method`, `confidence`. Xếp hạng: `score = (|impact_month| + 1) × W[confidence]`, W = cao 1.0 / trung bình 0.7 / thấp 0.45.

1. **Unit economics** — CM = LN trước ads / GMV. ROAS hoà vốn = 1/CM. ROAS mục tiêu = 1/(CM − target_net_margin × DT thuần/GMV).
2. **Phân bổ ngân sách (equi-marginal)** — OLS `attributed_gmv = a + b·ln(spend)` theo ngày (≥14 ngày, spend có biến thiên, R² ≥ 0.1); ROAS biên = b / spend TB. Nếu ROAS biên > ROAS TB → chặn ở ROAS TB × 0.85 (chi tiêu chạy theo nhu cầu). Không có đường cong → ROAS TB × 0.7. Hành động: biên ≥ 1.2×mục tiêu → +25%; ≥ hoà vốn → giữ; < hoà vốn → −30%; chưa chi → thử 3% GMV/ngày 14 ngày. Quy tắc scale 20–30%/tuần.
   Cảnh báo khi ROAS mục tiêu của GMV Max (TikTok gợi ý) < ROAS hoà vốn.
3. **Danh mục sản phẩm** — ABC × BCG × biên × ngày đủ hàng (stock / nhu cầu dự báo/ngày) → Scale / Sửa giá / Thu hoạch / Cắt / Nhập hàng; ưu tiên **ICE** (Impact × Confidence × Ease). Không đề xuất đẩy SKU còn < 14 ngày hàng (LEAD_TIME_DAYS).
4. **Kênh — GE-McKinsey 3×3** — Hấp dẫn = tăng trưởng thị trường sàn (market_signals) + CM + tốc độ tiền về; Sức mạnh = tăng trưởng của shop + tỷ trọng. Ô → Đầu tư / Chọn lọc / Thu hoạch.
5. **Content mix** — phễu theo nguồn (impressions → visitors → buyers): CVR, CTR, GPM (GMV/1.000 hiển thị), so cơ cấu nguồn trong plan.
6. **Khách hàng** — CLV 12 tháng (đóng góp/khách × tần suất) vs CAC (ads / khách mới); chuẩn LTV:CAC ≥ 3; RFM "At risk" → win-back.
7. **Mùa vụ** — chỉ số thứ trong tuần, ngày đôi (d==m), ngày lương (ngày 25) từ lịch sử shop → trọng số ngân sách cho lịch sự kiện; ngày chuẩn bị = sự kiện − 14.
8. **Khoảng cách kế hoạch** — còn thiếu = target − dự phóng run-rate → ngân sách ads cần ở ROAS biên + kiểm tra còn lãi.
9. **Xu hướng** — hashtag trending khớp CATEGORY_TAGS/tên SKU (bỏ dấu, STOP list, khớp đầu/cuối, substring ≥ 7 ký tự).

Thêm phương pháp: hàm thuần mới nhận DataFrame → trả dict; gọi trong `build()`; sinh recommendation đủ trường; thêm test trong `tests/test_strategy.py`; cập nhật file này + `features/strategy.md`.
