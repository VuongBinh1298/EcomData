# Health vs kế hoạch (`analytics/health.py`)

## Định dạng plan (`data/plan_YYYY-MM.json`, bảng `target_plans`)
```json
{"month":"2026-12","target_gmv":600000000,"aov":150000,"orders":4000,
 "weeks":[{"label":"Tuần 1","start":"2026-12-01","end":"2026-12-07","gmv":127000000}, ...],
 "channels":{"tiktok":{"gmv":469000000,"sources":{"LIVE":..,"VIDEO":..,"PRODUCT_CARD":..}},"shopee":{...},"lazada":{...}},
 "skus":[{"name":"...","sku":"(tuỳ chọn)","weeks":[...],"gmv":...}]}
```
Plan T12: 600tr (tuần 127/145/136/192tr; TikTok 469tr, Shopee 109tr, Lazada 22tr; 35 SKU).

## Tính toán
- `elapsed` = số ngày **đã trọn** trong tháng; target luỹ kế = tổng target các tuần đã qua + phần tỷ lệ của tuần đang chạy.
- pace = actual / target luỹ kế; dự phóng = actual / elapsed × số ngày tháng; cần/ngày = còn lại / ngày còn lại.
- Trạng thái: `status_of(ratio, good, warn)` → good nếu ≥ `pace_good_pct`, warn nếu ≥ `pace_warn_pct`, còn lại bad (chỉ số "càng thấp càng tốt" như huỷ/hoàn thì đảo chiều).
- Tuần: done nếu today > end, running nếu start ≤ today ≤ end, future.
- Điểm tổng = 100 × trung bình (good 1 / warn 0.5 / bad 0) trên tổng thể + kênh + chỉ số (bỏ `na`).
