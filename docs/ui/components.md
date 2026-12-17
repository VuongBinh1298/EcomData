# Component & helper (tái sử dụng, không viết lại)

| Tên | File | Dùng cho |
|---|---|---|
| Card({title, sub, right}) | components/ui.tsx | Khung mọi khối |
| Hero({label, value, status, statusText, sub, delta, invert}) | ui.tsx | KPI quan trọng nhất (tối đa 4/hàng) |
| Kpi({label, value, delta, invert, sub, status}) | ui.tsx | KPI phụ (`.kpis`, `.kpis.two`) |
| Delta({v, invert}) | ui.tsx | % thay đổi; `invert` cho chỉ số càng thấp càng tốt |
| Table({rows, cols, initialSort}) | ui.tsx | Bảng sort được |
| ChartTooltip, PlatformLegend | ui.tsx | Tooltip/legend Recharts thống nhất |
| Insight({level, title, detail}) | ui.tsx | Thẻ gợi ý/cảnh báo |
| Loading({q}) | ui.tsx | Trạng thái tải/lỗi của query |
| StatusBadge({s, text}), statusCls | components/Status.tsx | good / warn / bad / na — luôn có chữ |
| DateRange, useRange, lastN, qs, fmtD | components/DateRange.tsx | Menu: Hôm nay, Hôm qua, 7 ngày qua, 30 ngày qua, 3 tháng qua (90), Tuỳ chọn tháng (`monthRange`); preset cũ (180, tháng này, từ đầu năm…) vẫn dùng được nhưng không có trong menu |
| useRangeQuery(path, preset, extra) | rangeQuery.ts | DateRange + query gộp sẵn — dùng cho card mới |
| useApi(path, {refetch}), api(), ApiError | api.ts | Gọi API kèm cookie; 401 → `sa:unauthorized` |
| useAuth() | auth.tsx | user hiện tại, isAdmin, login/logout |
| vnd, num, short, vndK, pct, ddmm, PF_LABEL, PF_COLOR, PLATFORMS | format.ts | Định dạng & màu sàn |
