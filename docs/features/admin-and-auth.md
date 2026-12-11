# Đăng nhập, tài khoản, quản trị

## Đăng nhập (`/login`), Tài khoản (`/account`)
Cookie session httpOnly `sa_session`, 7 ngày. Sai 5 lần → khoá 5 phút. Đổi mật khẩu: ≥ 8 ký tự, có chữ và số. 401 ở bất kỳ API nào → frontend quay về login (event `sa:unauthorized`).

## Cấu hình & API key (`/admin/settings`, chỉ admin)
- Kết nối TikTok Shop OAuth (exchange code, trạng thái token).
- Form cấu hình theo nhóm: TikTok Shop, TikTok Ads, Shopee, Lazada, Đồng bộ, Ngưỡng phân tích, Ngưỡng health. Secret hiển thị dạng mask; để trống/giữ mask = không đổi; xoá giá trị thường = về mặc định `.env`.
- Trạng thái kết nối từng sàn hiện ở sidebar (mọi role) và banner đỏ khi kết nối thất bại hoặc mất kết nối; logic ở `technical/connectors-sync.md`. Shopee/Lazada đang `off` nên hiện "chưa kết nối".
- Lưu khoảng sync → reschedule ngay; lưu key sàn → reset connector.
- Kế hoạch mục tiêu: tải/upload JSON theo tháng. Log sync + nút "Sync ngay".

## Quản lý user (`/admin/users`, chỉ admin)
Tạo/sửa/xoá **seller** (đặt lại mật khẩu, khoá). Không tạo được admin; admin không bị sửa/xoá qua UI/API.
