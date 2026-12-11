# CLAUDE.md — Sales Analytics (TikTok Shop · Shopee · Lazada)

App local trên WSL: gom đơn 3 sàn mỗi 10 phút → phân tích sản phẩm, dự báo, dòng tiền, P&L, health vs kế hoạch, đề xuất chiến lược.
URL: http://sale-analyze.local · API docs: /docs · Ngôn ngữ UI & tài liệu: **tiếng Việt**; code/identifier: tiếng Anh.

## Đọc gì trước khi làm
Đây là bản đồ. Chi tiết nằm trong `docs/` — **đọc file liên quan trước khi sửa**, không đoán.

| Nhóm | File | Khi nào đọc |
|---|---|---|
| Chức năng | `docs/features/README.md` → từng trang | Thêm/sửa tính năng, trang |
| Business | `docs/business/kpi-formulas.md`, `cashflow-pnl.md`, `health-plan.md`, `strategy-methods.md`, `thresholds.md`, `market-data.md` | Sửa công thức, ngưỡng, logic đề xuất |
| Kỹ thuật | `docs/technical/architecture.md`, `data-model.md`, `api.md`, `connectors-sync.md`, `auth-security.md`, `deploy-ops.md`, `testing.md` | Sửa backend, DB, API, connector, triển khai |
| Skill | `docs/skills/tts-toolkit.md`, `tiktok-for-business.md`, `runbooks.md` | Dùng TTS toolkit / MCP TikTok, quy trình vận hành |
| Giao diện | `docs/ui/layout-navigation.md`, `components.md`, `design-tokens-charts.md` | Sửa frontend, biểu đồ, màu |
| Lịch sử quyết định | `docs/DECISIONS.md` | Trước khi đổi một hành vi đã có |

## Quy tắc bất biến (không phá khi thêm/sửa)
1. **Phân quyền**: chỉ 2 role `admin` / `seller`. Đúng **1 admin**, chỉ tạo bằng CLI `uv run python -m app.bootstrap create-admin <tên>`. API/UI chỉ tạo được seller; không sửa/xoá admin. Route mới: mặc định `Depends(current_user)`; cấu hình/key/user/sync → `require_admin` dưới `/api/admin`.
2. **Bí mật**: không in/ghi secret ra chat, log, file docs. Key nhập ở UI Cấu hình (mã hoá Fernet bằng `APP_SECRET_KEY` trong `.env`) hoặc `.env`. Không commit `.env`. Không lưu mật khẩu admin/sudo ở đâu cả.
3. **Ads chỉ đọc**: mọi lệnh TikTok/Shopee Ads là read-only trừ khi user yêu cầu rõ ràng thay đổi campaign.
4. **Không chạy** `tts_open_toolkit setup cc` (cài hook ghi log prompt).
5. **Hợp đồng date range**: mọi endpoint phân tích nhận `start`,`end` (YYYY-MM-DD, tối đa 400 ngày); kỳ so sánh = kỳ liền trước cùng độ dài (`prev_period`). Mỗi biểu đồ có DateRange riêng.
6. **Công thức KPI chỉ có một nguồn**: `analytics/core.py` (`fact_lines`, `_kpis`, `_with_ads`). Không tính lại GMV/LN ở chỗ khác hay ở frontend.
7. **Sync không được fail vì phần phụ**: lỗi enrichment (traffic/sản phẩm/ads) ghi vào `sync_logs.error` dạng `enrichment: ...`, không chặn sync đơn. Upsert idempotent theo khoá tự nhiên.
8. **Schema thay đổi = additive**: `create_all` + `ALTER TABLE ... ADD COLUMN IF NOT EXISTS` trong `db.init_db`. Không drop/rename cột có dữ liệu.
9. **Cấu hình runtime**: tham số mới mà admin cần chỉnh → thêm vào `config.Settings` **và** `runtime_config.FIELDS` (đúng group, `secret=True` nếu là key).
10. **Đề xuất phải giải thích được**: mỗi recommendation có `method`, `detail` kèm số liệu, `confidence`. Không thêm "AI đoán" không có công thức.
11. **Dữ liệu mock/sandbox phải được ghi rõ** trên UI/báo cáo; không trình bày như số thật.
12. **Biểu đồ**: theo `docs/ui/design-tokens-charts.md` (1 trục Y, màu theo sàn cố định, status có nhãn + màu, animation off).
13. **Chỉ dữ liệu thật từ API**: số liệu chỉ lấy từ API đúng của sàn (đã uỷ quyền). Không tự sinh dữ liệu, không dùng sandbox hay mock để tính KPI/health/dự báo/chiến lược. Sàn chưa kết nối API thì `{p}_SOURCE=off` và không có dữ liệu. Không seed giá vốn/đơn/chi phí giả.

## Definition of done (mỗi thay đổi)
- `make test` (pytest) pass; thêm test cho công thức/logic mới.
- `cd frontend && npx vite build` không lỗi TS (cần `source ~/.nvm/nvm.sh`).
- `sudo systemctl restart sales-analytics-api` nếu đổi backend; kiểm tra endpoint bằng curl có cookie đăng nhập.
- Chụp/kiểm tra trang bị ảnh hưởng: không lỗi console, không tràn ngang.
- **Cập nhật docs**: file feature tương ứng + business/technical/ui liên quan + 1 dòng trong `docs/DECISIONS.md` nếu đổi hành vi. README giữ ngắn cho người dùng.
- Xoá user/dữ liệu test tạo ra trong lúc kiểm tra.

## Lệnh nhanh
```
make up | make test | make psql | make backend (dev) | make frontend (dev :5173)
sudo systemctl restart sales-analytics-api ; journalctl -u sales-analytics-api -f
cd frontend && source ~/.nvm/nvm.sh && npx vite build      # nginx phục vụ frontend/dist
```

## Trạng thái hiện tại (2026-12-10)
TikTok Shop = connector **live** trỏ production `open-api.tiktokglobalshop.com`, shop thật "Oh Smile Nutss" đã uỷ quyền 2026-12-09 07:05 UTC. Dữ liệu sandbox và mock cũ đã được xoá khỏi DB (2026-12-10).
Shopee, Lazada = `off`, chờ kết nối API thật. Ads TikTok = số thật import từ `data/tiktok_ads_*.json` (source `import`).
Sandbox `/sandbox/tiktok` chỉ còn để test, không dùng cho số liệu.
Chưa có token TikTok Marketing API. Kế hoạch tháng 12 = `data/plan_2026-12.json` (Masterfile 600tr).

