# Health vs kế hoạch
> Tab `/health` đã gỡ (2026-12-17). Logic vẫn dùng cho thẻ Hero "GMV vs kế hoạch" trên Tổng quan (`/api/health-check`).

Mục đích: biết **ngay** tháng này đang tốt/xấu so với Masterfile (Google Sheet "Masterfile Tháng 12 - Kịch bản 600tr").

- Chọn tháng (`/api/health-check/months`). Plan lấy từ bảng `target_plans`, seed từ `data/plan_YYYY-MM.json` lúc khởi động nếu chưa có.
- Hiển thị: điểm tổng (0–100), pace luỹ kế, còn phải bán, cần bán/ngày, dự phóng cuối tháng (run-rate), theo **kênh** (TikTok/Shopee/Lazada + nguồn LIVE/Video/Thẻ), theo **tuần** (done/running/future), theo **SKU**, và các chỉ số AOV, đơn, huỷ, hoàn, biên ròng, ROAS so ngưỡng.
- Chỉ tính **ngày đã trọn** (hôm nay chưa kết thúc không tính vào pace).
- SKU kế hoạch khớp đơn theo `sku` nếu có, không thì theo tên chuẩn hoá (bỏ dấu, lowercase).
- Admin tải/upload plan JSON ở trang Cấu hình. Định dạng: `docs/business/health-plan.md`.
