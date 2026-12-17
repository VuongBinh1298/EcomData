# Ngưỡng (admin chỉnh ở Cấu hình; mặc định trong `config.py`)

| Khoá | Mặc định | Dùng cho |
|---|---|---|
| overdue_grace_days | 3 | Dòng tiền: đơn quá hạn |
| mismatch_tolerance_pct | 1.0 | Dòng tiền: lệch tiền |
| low_margin_pct | 8 | Insights: SKU biên thấp |
| high_return_pct | 6 | Insights: hoàn cao |
| max_cancel_pct | 5 | Health/insights: huỷ cao |
| min_net_margin_pct | 10 | Health: biên ròng |
| min_roas | 4.0 | Health: ROAS |
| pace_good_pct / pace_warn_pct | 100 / 90 | Health: pace |
| target_net_margin_pct | 10 | Không còn module nào dùng (gỡ Đề xuất chiến lược 2026-12-17); giữ để tương thích cấu hình |
| sync_interval_min | 10 | Lịch sync |
| history_days | 180 | Lần sync live đầu tiên |

Thêm ngưỡng mới: `config.Settings` + `runtime_config.FIELDS` + `service.thresholds()` + bảng này.
