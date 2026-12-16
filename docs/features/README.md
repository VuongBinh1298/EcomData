# Chức năng — danh sách trang

| Route | Trang | Quyền | File UI | API chính | Chi tiết |
|---|---|---|---|---|---|
| `/login` | Đăng nhập | công khai | `pages/Login.tsx` | `/api/auth/login` | admin-and-auth.md |
| `/` | Tổng quan | mọi user | `pages/Overview.tsx` | `/api/overview`, `/api/insights`, `/api/status` | dashboards.md |
| `/health` | Health vs kế hoạch | mọi user | `pages/Health.tsx` | `/api/health-check` | health.md |
| `/strategy` | Đề xuất chiến lược | mọi user | `pages/Strategy.tsx` | `/api/strategy`, `/api/strategy/sources` | strategy.md |
| `/products` | Hiệu suất sản phẩm | mọi user | `pages/Products.tsx` | `/api/products` | dashboards.md |
| `/cashflow` | Dòng tiền | mọi user | `pages/Cashflow.tsx` | `/api/cashflow` | dashboards.md |
| `/wallet` | Ví sàn (TikTok / Shopee / Lazada) | mọi user | `pages/Wallet.tsx` | `/api/wallet` | dashboards.md |
| `/money` | Dòng tiền tổng | mọi user | `pages/Money.tsx` | `/api/money` | dashboards.md |
| `/pnl` | Lời / Lỗ | mọi user | `pages/Pnl.tsx` | `/api/pnl` | dashboards.md |
| `/ads` | Phân tích Ads | mọi user | `pages/Ads.tsx` | `/api/ads/channels`, `/api/ads/monitor` | dashboards.md |
| `/customers` | Khách hàng (RFM) | mọi user | `pages/Customers.tsx` | `/api/customers/rfm` | dashboards.md |
| `/inputs` | Giá vốn & Ads | mọi user | `pages/Inputs.tsx` | `/api/costs*`, `/api/ads*` | inputs.md |
| `/account` | Tài khoản | mọi user | `pages/Account.tsx` | `/api/auth/change-password` | admin-and-auth.md |
| `/admin/settings` | Cấu hình & API key | admin | `pages/admin/Settings.tsx` | `/api/admin/*` | admin-and-auth.md |
| `/admin/users` | Quản lý user | admin | `pages/admin/Users.tsx` | `/api/admin/users` | admin-and-auth.md |

Nền chung: sync tự động mỗi `sync_interval_min` (mặc định 10'), frontend refetch 60s, mỗi card biểu đồ có bộ chọn khoảng ngày riêng (Hôm nay / Hôm qua / 7–180 ngày / tháng này / tháng trước / chọn tháng / từ đầu năm / tuỳ chọn).

Thêm trang mới: tạo `pages/X.tsx` → route trong `App.tsx` + mục nav → endpoint trong `api/routes.py` (hoặc `admin.py`) → hàm `get_x` có cache trong `analytics/service.py` → logic thuần trong `analytics/*.py` + test → thêm dòng vào bảng này + file feature.
