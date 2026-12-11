# Giá vốn & Ads (`/inputs`)
- **Giá vốn**: bảng **Barcode** → `cost_price`; sửa trực tiếp hoặc upload CSV (`barcode,cost_price[,name]`, chấp nhận thêm header `sku`). Khoá là barcode, SKU thống nhất cho cả 3 sàn; giá vốn khớp với dòng đơn qua `seller_sku` trên sàn. Bảng `product_costs` (cột `sku` lưu barcode). Lời/lỗ (`analytics/core.py`) lấy giá vốn theo khoá này. Thiếu giá vốn = coi 0 (LN bị thổi phồng → insights cảnh báo).
- **Chi phí ads**: theo ngày × sàn, nhập tay (`source='manual'`) — không bị sync ghi đè. Dòng `api`/`mock`/`import` do hệ thống quản lý.
