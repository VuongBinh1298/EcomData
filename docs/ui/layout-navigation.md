# Bố cục & điều hướng

- Khối sync dưới sidebar có một dòng trạng thái kết nối mỗi sàn (✓ đã kết nối · … chờ sync · ✕ không thành công/mất kết nối · – off · ▲ mock). Khi có sàn `failed` hoặc `lost`, đầu trang hiện banner đỏ `notice-bad` liệt kê lỗi. Dữ liệu từ `/status` → `connections`, làm mới mỗi 60 giây.
- Sidebar trái sticky cao 100vh: nhóm báo cáo (Tổng quan, Health vs kế hoạch, Đề xuất chiến lược, Hiệu suất sản phẩm, Dự báo, Dòng tiền, Lời/Lỗ, Khách hàng, Giá vốn & Ads) → nhóm **Quản trị** chỉ admin (Cấu hình & API key, Quản lý user) → footer (tên user, Tài khoản, Đăng xuất).
- Trang = tiêu đề + mô tả ngắn + lưới `.grid` các `Card`. `.grid > * { min-width: 0 }` để bảng/biểu đồ không tràn.
- Mỗi Card có biểu đồ/bảng phụ thuộc thời gian đặt `DateRange` ở góc phải (`right` prop). Không dùng bộ chọn ngày toàn trang.
- Thứ tự ưu tiên thông tin: Hero KPI → cảnh báo/gợi ý → biểu đồ xu hướng → bảng chi tiết.
- Route admin trong `App.tsx` bọc `isAdmin ? <Page/> : <Navigate to="/"/>`; backend vẫn kiểm tra quyền.
- Ngôn ngữ UI tiếng Việt; tiền `vnd()` (1.234.567đ), rút gọn `short()`/`vndK()`, phần trăm `pct()`, ngày dd/mm.
